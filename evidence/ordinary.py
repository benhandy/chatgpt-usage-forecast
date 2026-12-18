"""Recognize ordinary tables, conserve invoice lines and isolate supplementary evidence."""
from collections import defaultdict
from hashlib import sha256
import re

from . import bill_header, charges as c, export_profiles, headings, invoice_identity, operational, statements, tables
from .charges import Invalid, Question, fmt, require
from .ingest import display

LABEL = {'invoice':'Bill', 'usage':'Usage', 'deployment':'Deployment', 'routing':'Routing',
         'quality':'Quality checks', 'reported':'Reported cost'}
VERSION = 'layout-3'
LAYOUT = {'amount','cost','billed','billedamount','billedcost','invoicedamount','listcost',
          'gross','net','netcost','netamount','grossamount','grosscost','listamount','actualcost',
          'charge','totalcost','listprice','discountedcost'}


def _detect(sheet):
    for offset, (row, cells) in enumerate(sheet[:25]):
        headers = [s.strip() for s in cells]
        fields = [c.key(k) for k in headers]
        profile = export_profiles.detect(headers)
        cols = c.amounts(fields)
        role = operational.role(fields)
        if role in ('deployment','routing','quality'):
            # Keep the quality warning visible even on an unusable attachment.
            return offset, fields, role, profile, cols
        elif profile:
            role = 'reported'
            cols = {profile['amount']: ('cost','')}
        elif cols and (len(fields) >= 2 and (set(fields).intersection(c.CURRENCY + c.DATE + c.KIND + c.ID)
                                             or any(v[1] for v in cols.values()))):
            role = 'reported' if role == 'usage' and not set(fields) & {'invoiceid','invoicenumber','billedamount','billedcost'} else 'invoice'
        if role and len(fields) >= 2 and offset + 1 < len(sheet):
            return offset, fields, role, profile, cols
    return None


_FINANCIAL_VALUE = re.compile(
    r'(?:(?:grand|current[ _-]*charges|new[ _-]*charges|invoice|statement|net|sub|project)[ _-]*)?total'
    r'|(?:(?:new|current)[ _-]*charges|amount[ _-]*(?:due|paid|payable)|(?:previous|opening|prior)[ _-]*balance)'
    r'|payments?(?:[ _-]*applied)?|(?:usd?[ _-]*)?cents?|minor[ _-]*units?|micros?'
    r'|list[ _-]*price|provisional|draft|void(?:ed)?|cancelled|superseded|pro[ _-]*forma', re.I)


_SUMMARY_HINT = re.compile('total|due|balance|payment|new charges|current charges')
_LEADING = frozenset(c.ID + c.DATE + c.KIND + ('provider','vendor','label','name','linelabel','linedescription'))
_FALLBACK = {'project','product','model','account','workspace'}


def _records(data, fields, role, profile):
    nonempty = [f for f in fields if f]
    require(len(nonempty) == len(set(nonempty)), 'Use distinct column headers. Two names have the same meaning.')
    require(0 < len(data) <= 100_032, tables.SIZE)
    k = profile['kind'] if profile else c.first(fields, c.KIND)
    # Unknown metadata is never authoritative. If it carries a control
    # or unit instead of a harmless annotation, stop before adding rows.
    known = (set(c.DATE + c.ID + c.END + c.CURRENCY + c.KIND + c.DIMENSIONS) |
             set(c.COST) | {'unit','units','amountunit','costunit','moneyunit','currencyunit',
                            'amountunits','costunits','moneyunits','currencyunits','note','notes',
                            'internalnote','comment','comments','nota','notas','memo'})
    status = [f for f in fields if f.endswith('status')]
    inspect = [(i,f) for i,f in enumerate(fields) if f not in known and f]
    # Determine the label columns once. Retain the conditional fallback for
    # rows without any line identifier, date or type.
    leading = [f for f in fields if f in _LEADING]
    fallback = leading + [f for f in fields if f in _FALLBACK]
    categories = {}
    untyped = [f for f in fields if f in ('memo','details','narrative','comment','notes')] if k is None and c.first(fields,c.ID) is None else []
    for_label = re.compile(r'charge|total|due|balance|payment|credit|tax|adjust|refund|rebate|discount',re.I)
    lines = []
    for ordinal, (row, cells) in enumerate(data):
        if ordinal % 1024 == 0:
            tables.checkpoint()
        require(len(cells) <= len(fields) or not any(cells[len(fields):]),
                f'Row {row} is wider than the header. Check quotes and separators.')
        record = {key: cells[i].strip() if i < len(cells) else '' for i,key in enumerate(fields) if key}
        if '' in fields:
            # A discarded header must never be invisible to the strict join.
            require(not any(i < len(cells) and cells[i].strip() for i,key in enumerate(fields) if not key),
                    f'Row {row} contains a value without a readable heading.')
            record['?'] = ''
        if role in ('invoice','reported'):
            if untyped:
                require(not any(for_label.search(record[h]) for h in untyped),
                        f'Row {row} may contain a summary or adjustment. Supply a line type column.')
            raw = record[fields[k]] if k is not None else ''
            # Only an explicit line label or a leading ledger field can be a
            # footer. Notes, names of contacts and arbitrary text have no weight.
            if not profile:
                for col,field in inspect:
                    text = record[field]
                    if not text or len(text)>70:
                        continue
                    # Ignore free-form notes, but never let an unrecognized
                    # ledger field silently change scale, basis or authority.
                    if field in ('label','name','linelabel','linedescription'):
                        require(not re.fullmatch(r'(?:usd?)?cents?|minorunits?|micros?', c.key(text)),
                                f'Row {row} needs an explicit amount unit.')
                        if field != 'name':
                            c.kind(text, None)
                        continue
                    if text[0].isalpha() and (len(text) >= 4 or text.lower() == 'tax'):
                        require(not _FINANCIAL_VALUE.fullmatch(text),
                                f'Check column {c.letter(col)} on row {row}. Label the units and summaries explicitly.')
                scan = leading if raw or any(record.get(name) for name in c.ID + c.DATE) else fallback
                checks = set()
                for field in scan:
                    text = record[field]
                    if _SUMMARY_HINT.search(text.lower()):
                        label = c.kind(text, None)
                        if label in c.SUMMARY:
                            checks.add(label)
                if checks:
                    require(len(checks)==1 and (not raw or c.kind(raw,None) in checks),
                            f'Row {row} contains conflicting summary and line labels.')
            # A normalized role is not a second piece of source evidence.
            if not profile and checks:
                category = next(iter(checks))
            else:
                category = categories.get(raw)
                if category is None:
                    category = c.kind(raw, profile)
                    if len(categories) < 128 and len(raw) <= 64:
                        categories[raw] = category
            if not profile:
                blocked = {'void','voided','pending','cancelled','canceled','proforma','superseded',
                           'provisional','deleted','reversed','previouscharges','estimate','estimated','draft','planned','forecast','projected'}
                normalized = c.key(raw)
                require(normalized not in blocked and all(not record[f] or c.key(record[f]) in {
                            'posted','final','finalized','issued','billed','invoiced','approved','paid',
                            'partiallypaid','unpaid','settled','complete','completed','confirmed'} for f in status),
                        f'Row {row} may be provisional or canceled. Export final charges only.')
                if k is not None and fields[k] in ('type','linetype','chargetype','kind','chargekind','linekind'):
                    require(category != 'service' or normalized in {
                            '','service','services','charge','charges','item','line','lineitem','servicecharge','fee',
                            'usage','usagecharge','consumption','consumptioncharge','metered','meteredusage',
                            'overage','overagecharge','variable','compute','storage','support','purchase',
                            'recurring','recurringcharge','commitment','minimum','hosting','cost','expense'},
                            f'Check the type of entry on row {row}. Include final charges and explicit adjustments.')
                if record.get('description') and fields[k] != 'description':
                    extra = c.kind(record['description'], None)
                    require(extra in ('service',category) or {extra,category} <= {'fixed','service'},
                            f'Check the line type and description on row {row}.')
                if category in c.SUMMARY:
                    require(not any(record.get(k) for k in ('rowid','periodstart','periodendexclusive')),
                            f'Check the scope of summary row {row}. Export separate statements.')
                elif record.get('type','').lower() != category:
                    record['?'] = ''
            record['type'] = category
        lines.append((row, record))
    return lines


def _layout(fields, cols, lines, selected, header, role):
    if len(cols) < 2 or any(fields[i] not in LAYOUT for i in cols):
        return
    # Opt in only on known shapes. A novel field could identify a new
    # supplier or account. Never fingerprint the values in those columns.
    allowed = set(c.DATE+c.END+c.ID+c.KIND+c.CURRENCY) | LAYOUT | {
        'project','projectid','note','notes','comment','comments','private'}
    if not set(fields) <= allowed:
        return
    if set(fields) & {'project','projectid'} and {fields[i] for i in cols} != {'billedcost','listcost'}:
        return
    unit = c.first(fields,c.CURRENCY)
    if unit is None:
        return
    codes = set(d[fields[unit]].upper() for _,d in lines)
    if len(codes) != 1 or not codes <= c.SUPPORTED:
        return
    # Only closed-vocabulary roles go into a key. Never hash customer labels.
    shape = sorted(fields)

    def sign(text):
        if text.startswith(('-', '(')):
            return text[0]
        return 'suffix' if text.endswith('-') else 'positive'

    # A sign change in one column can offset a change in another row.
    # Compare joint patterns, invariant to column order.
    signs = sorted({(d['type'],tuple(sorted((fields[i],sign(d[fields[i]])) for i in cols)))
                    for _,d in lines})
    token = repr([VERSION,selected,header,role,shape,sorted(codes),len(fields),signs])
    return sha256(token.encode()).hexdigest()


def _monthly_cover(sheet):
    """A title and reference may veto a match, never establish one."""
    if len(sheet) != 2 or any(len(cells) != 2 for _,cells in sheet):
        return None
    (_, (title, month)), (_, (label, reference)) = sheet
    if (re.fullmatch(r'(?:[^0-9$€¥£¢]{1,80} · )?monthly statement', title, re.I)
            and re.fullmatch(r'[0-9]{4}-(?:0[1-9]|1[012])', month)
            and c.key(label) in ('statementid','invoiceid') and reference.strip()):
        return month, reference.strip()


def _may_hold_money(sheet):
    for _,cells in sheet:
        if len(cells) == 2:
            metadata = c.key(cells[0])
            if metadata in ('printedcopies', 'page', 'pages', 'pagesize') and cells[1].isdigit():
                continue
            if metadata in c.MONTH and re.fullmatch(r'[0-9]{4}-(?:0[1-9]|1[012])', cells[1]):
                continue
        for cell in cells:
            if any(code.upper() in c.SUPPORTED for code in re.findall(r'\b[a-zA-Z]{3}\b',cell)):
                return True
            if any(symbol in cell for symbol in '$€¥£¢') or c.key(cell) in c.CURRENCY:
                return True
            # Unknown labels and languages are common. Even a single
            # unexplained number can be a material adjustment.
            if re.fullmatch(r'[+()\d.,\s-]+',cell.strip()) and re.search(r'\d',cell):
                return True
            if re.search(r'(?i)\b(?:credits?|refunds?|tax|payments?|prepaid|adjustments?|total|cost|fees?|surcharges?|chargebacks?|charges?|discounts?|balance)\b.*\d', cell):
                return True
    return False


def _multiplicities(data, fields, cols):
    """Factor repeated service events only for a standalone, plain text ledger.

    All cells already passed the decoder, header and page guards. Validate
    every line ID before removing it from the equality key. Keep the first
    ten rows verbatim for the trace. A late exception to the shape reverts
    the *entire* input to normal row processing, without changing its order.
    """
    if not (1024 <= len(data) <= 100000 and len(cols) == 1 and
            len(fields) == len(set(fields)) and 'lineid' in fields and
            'currency' in fields and 'type' in fields):
        return data, None
    amount = next(iter(cols))
    if fields[amount] not in ('cost','amount','billedcost','lineamount','netamount'):
        return data, None
    if set(fields) - {fields[amount], 'lineid', 'type','currency','servicedate','date',
                      'project','provider','vendor','quantity','model','account','workspace','workflow'}:
        return data, None
    identifier, kind, ccy = map(fields.index, ('lineid','type','currency'))
    first_code = None
    identities, groups, weights, kept = set(), {}, {}, []
    for i, entry in enumerate(data):
        if i % 1024 == 0:
            tables.checkpoint()
        row, cells = entry
        if len(cells) != len(fields):
            return data, None
        key = cells[identifier].strip()
        if (not key or key in identities or _SUMMARY_HINT.search(key.lower()) or
                cells[kind].lower() not in ('service','charge','usage','subscription') or
                not _PLAIN_AMOUNT.fullmatch(cells[amount])):
            return data, None
        if i == 0:
            first_code = cells[ccy]
        if cells[ccy] != first_code:
            return data, None
        identities.add(key)
        signature = tuple(cells[:identifier] + cells[identifier+1:])
        if i < 10 or signature not in groups:
            if len(groups) >= 1024:
                return data, None
            kept.append(entry)
            groups[signature] = row
            weights[row] = 1
        else:
            weights[groups[signature]] += 1
    return kept, weights


_PLAIN_AMOUNT = re.compile(r'-?(?:0|[1-9][0-9]{0,14})(?:[.][0-9]{1,2})?')


def _workspace(sheet, scope):
    """The trusted exporter scopes unlabeled bills. Never override a stated scope."""
    # Only an explicit tabular workspace key is supported in a scoped import.
    # Decline vertical labels and unclear metadata even on a secondary sheet.
    columns = set()
    for number, cells in sheet:
        if number % 1024 == 0:
            tables.checkpoint()
        for i, value in enumerate(cells):
            if i in columns:
                require(value.strip() == scope, 'Check the workspace on this bill.')
                continue
            if not value or value.isascii() and 'work' not in value.lower() and 'tenant' not in value.lower():
                continue
            name = c.key(value)
            if 'workspace' in name or 'tenant' in name:
                require(name in ('workspace', 'workspaceid', 'workspacename') and
                        len(cells) >= 3 and any(c.key(x) in c.CURRENCY + c.KIND + c.ID for x in cells),
                        'Check the workspace on this bill.')
                columns.add(i)
        require(all(i < len(cells) for i in columns), 'Check the workspace on this bill.')


def _parse(raw, choices, memory, item, *, standalone=False, crosswalk=None, workspace_scope=None):
    from . import posted_register, regions, settlement, structured_bill
    doc = structured_bill.extract(raw)
    if doc is None:
        sheets = tables.read(raw)
        if standalone and crosswalk is None and workspace_scope is None and regions.interest(sheets):
            from .bundles import choose
            selected = choose(sheets, raw, choices, item)
            if selected:
                return selected
        doc = posted_register.extract(sheets) or regions.extract(sheets)
    if doc is not None:
        require(standalone, 'Review each itemized statement separately. No balances were combined.')
        require(crosswalk is None, 'Review this statement without a separate invoice mapping.')
        return 'statement', dict(count=len(doc.lines), view=settlement.review(doc, choices, item, workspace_scope))
    tables.checkpoint()
    candidates = []
    prepared = {}
    identities = set()
    covers = []
    local_binding = None
    if crosswalk is not None:
        require(standalone, 'Check the scoped invoice reference against a single workbook.')
        invoice_identity.validate(crosswalk)
    for idx, original in sheets:
        if workspace_scope is not None:
            _workspace(original, workspace_scope)
        normalized, header_notes = (bill_header.expand(original)
                                    if standalone and len(sheets) == 1 else (original, []))
        sheet, notes = headings.prepare(normalized, multi=len(sheets) > 1)
        notes = header_notes + notes
        if workspace_scope is not None and sheet != original:
            _workspace(sheet, workspace_scope)
        if match := _detect(sheet):
            if len(sheets) > 1 and 'invoiceid' in match[1]:
                # An alias useful for reading one export need not denote the
                # same key in a different accounting system's summary.
                source_row = sheet[match[0]][0]
                source = next(row for n, row in original if n == source_row)
                fields = {c.key(value) for value in source}
                names = fields & {'statementid', 'billingdocumentid'}
                identities.update(names or {'invoiceid'})
            candidates.append((idx,sheet,match))
            if notes:
                prepared[idx] = notes
        elif len(sheets) > 1 and (entry := statements.vertical(idx, sheet) or statements.horizontal(idx, sheet)):
            if 'invoiceid' in entry[2][1]:
                identities.add('invoiceid')
            candidates.append(entry)
        elif len(sheets)>1 and (binding := invoice_identity.binding(idx, sheet)):
            require(local_binding is None, 'The workbook has competing invoice reference tables.')
            local_binding = binding
        elif len(sheets)>1 and (cover := _monthly_cover(sheet)):
            covers.append((idx,cover))
        elif len(sheets)>1 and _may_hold_money(sheet):
            raise Invalid(f'Sheet {idx} may contain additional money. Check its headers or separate it.')
    require(candidates, 'We could not read this layout. For a bill, export itemized rows with amount and currency. '
                        'Keep statement totals in the same workbook.')
    require(len(identities) <= 1, 'The sheets identify different documents. Check the invoice and statement IDs.')
    # An unkeyed workbook metric can refer to one uniquely identified
    # statement. Keep that local namespace isolated from keyed joins.
    if len(candidates) == 2 and any(set(m[1]) == {'metric','currency','amount'} for _,_,m in candidates):
        for _, _, (_, fields, _, _, _) in candidates:
            if (fields.count('statementid') == 1 and not set(c.INVOICE) & set(fields)
                    and 'billingdocumentid' not in fields):
                fields[fields.index('statementid')] = 'invoiceid'
    for idx, sheet, match in candidates:
        if match[2] == 'invoice' and not match[3]:
            statements.key_columns(idx, sheet, match, multi=len(candidates) > 1)
    groups = _separate(candidates) if len(candidates) > 1 else None
    require(not covers or (not groups and len(covers)==1),
            'Check the cover against a single statement.')
    if crosswalk is not None or local_binding is not None:
        require(not groups and len(candidates) >= 2 and
                sum(statements.section(e) == 'summary' for e in candidates) == 1,
                'Apply each invoice reference to one statement and its detail.')
    if groups:
        # A file-level mapping is unsafe across independently scoped bills.
        # Check the sections independently and retain qualified local facts.
        item.update(role='Separate bills', notes=[])
        sections, blocked, count = [], False, 0
        for group in groups:
            label = 'Sheets ' + ', '.join(str(entry[0]) for entry in group)
            if len(group) == 1:
                label = f'Sheet {group[0][0]}'
            part = {}
            try:
                local = {x[0]: prepared[x[0]] for x in group if x[0] in prepared}
                role, ledger = _section(raw, {}, {}, part, group, local, sheets, False, separate=True)
                require(role == 'invoice' and len(ledger['groups']) == 1,
                        'Keep each bill in one currency.')
                count += ledger['count']
                info = dict(facts=[])
                _describe(info, ledger, False)
                caption = info['caption']
                if 'residual' in info:
                    caption = 'Disputed · ' + ledger['dates']
                    blocked = True
                sections.append(dict(label=label, amount=info['title'], detail=caption))
                item['notes'].extend([f"{label} · {info['title']} {caption}", *part['notes'], info['detail']])
            except (Invalid, Question) as e:
                reason = str(e) if isinstance(e, Invalid) else e.data['text']
                item['notes'].append(f'{label} · {reason}')
                blocked = True
        if blocked:
            raise Invalid('Some bills need a separate check. See the sheet numbers in How we read this.')
        return 'separate', dict(count=count, sections=sections)
    role, ledger = _section(raw, choices, memory, item, candidates, prepared, sheets, standalone,
                            crosswalk=crosswalk, local=local_binding, heading_currency=bool(header_notes))
    if covers:
        idx, (month, reference) = covers[0]
        require(role == 'invoice' and ledger['invoices'] == {reference} and ledger['dated']
                and all(ledger[k].isoformat()[:7] == month for k in ('low','high')),
                f'Check the invoice reference and month on cover sheet {idx} against the charge lines.')
        item['notes'].append(f'Sheet {idx} · the cover agrees on reference and month. No charges added.')
    return role, ledger


def _separate(entries):
    """Partition only on one explicit, complete invoice key. Never join by value."""
    by_id = defaultdict(list)
    references = set()
    common = None
    for entry in entries:
        _, sheet, (off, fields, role, profile, _) = entry
        names = set(fields).intersection(c.INVOICE)
        if role != 'invoice' or profile or len(names) != 1:
            return None
        name = names.pop()
        if fields.count(name) != 1 or common and common != name:
            return None
        common = name
        for i, key in enumerate(fields):
            if key in {'originalinvoiceid','originalinvoicenumber','replacesinvoiceid','supersedesinvoiceid'}:
                references.update(row[i].strip() for _, row in sheet[off+1:] if i < len(row))
        col = fields.index(name)
        values = {row[col].strip() if col < len(row) else '' for _, row in sheet[off+1:]}
        if len(values) != 1 or '' in values:
            return None
        by_id[values.pop()].append(entry)
    if len(by_id) <= 1:
        return None
    require(not references.intersection(by_id),
            'A bill references another invoice in this workbook. Review the original and its adjustment separately.')
    require(all(any(statements.section(e) == 'detail' for e in g) for g in by_id.values()),
            'An invoice ID on a summary has no matching detail. Check the invoice IDs on both sheets.')
    return list(by_id.values())


def _section(raw, choices, memory, item, candidates, prepared, sheets, standalone, separate=False,
             *, crosswalk=None, local=None, heading_currency=False):
    candidates, partitions = statements.partitions(candidates) if len(candidates)>1 else (candidates,[])
    unlinked = None
    try:
        paired = statements.linked(candidates, partitioned=bool(partitions), crosswalk=crosswalk, local=local)
    except invoice_identity.MissingLink as error:
        # Read only the intact detail, never using an unbound control to
        # resolve a separator, select a column, establish scope or settle.
        if separate or not standalone or crosswalk is not None or local is not None:
            raise
        detail, summary = sorted(candidates, key=statements.section)
        candidates, paired, unlinked = [detail], None, (error, summary)
    if paired:
        candidates = [paired[0]]
    unique = len(candidates) == 1
    if len(candidates) > 1:
        if 'sheet' not in choices:
            raise Question('sheet','Which sheet should we use?',
                           [dict(value=str(i), label=f'Sheet {i} · {LABEL[m[2]]}',
                                 detail=f'Header row {s[m[0]][0]} · {len(s)-m[0]-1:,} rows') for i,s,m in candidates],
                           'Other sheets stay out of the calculation.')
        candidates = [entry for entry in candidates if str(entry[0]) == choices['sheet']]
        require(candidates, 'Choose the sheet again.')
    index, sheet, (offset, fields, role, profile, cols) = candidates[0]
    header = sheet[offset][0]
    item.update(role=profile['name'] if profile else LABEL[role],
                notes=[f'Sheet {index} of {len(sheets)} · header row {header} · {len(sheet)-offset-1:,} rows below'])
    if heading_currency:
        item['notes'][0] = f'Sheet {index} · {len(sheet)-offset-1:,} records below header row {header}.'
    if raw.startswith(b'PK'):
        item['notes'].append('We read hidden rows too. Filters do not change the total.')
    for idx,notes in prepared.items():
        item['notes'].extend(f'Sheet {idx} · {note}' for note in notes)
    if partitions:
        item['notes'].extend(statements.partition_notes(partitions))
    if len(sheets) > 1 and not paired and not partitions and not separate and not unlinked:
        item['notes'].append('Only this sheet had a recognized table. Other sheets were excluded.'
                             if unique else 'You chose this sheet. Other sheets were excluded.')
    order = {note for notes in prepared.values() for note in notes if note.startswith('Header date convention')}
    if order:
        require(len(order)==1, 'Check for competing date conventions across the workbook.')
        choices = dict(choices,dates='dmy' if next(iter(order)).endswith('day first') else 'mdy')
    detail = sheet[offset+1:]
    weights = None
    if (standalone and role == 'invoice' and not profile and not choices and
            not prepared and len(sheets) == 1 and not raw.startswith(b'PK') and
            not raw.lstrip().startswith((b'{', b'[', b'\xff\xfe', b'\xfe\xff'))):
        detail, weights = _multiplicities(detail, fields, cols)
    if role == 'invoice' and not profile:
        statements.check_single(index, detail, fields)
        if invoice_identity.PAIR <= set(fields):
            fields, detail = invoice_identity.columns(fields, detail, item['notes'])
    lines = _records(detail, fields, role, profile)
    if role not in ('invoice','reported'):
        item['notes'].append('Separate evidence · adds no charges.')
        if role == 'quality':
            failures = list(operational.critical_rows(lines))
            if failures:
                item['failure'] = 'Check quality ' + ('row ' if len(failures)==1 else 'rows ') + ', '.join(
                    str(n) for n in failures[:5]) + (' and others' if len(failures)>5 else '') + '.'
                item['notes'].append(item['failure'])
        if role == 'deployment' and len(lines) == 1:
            row, data = lines[0]
            positions = [f'{label} {c.letter(fields.index(field))}' for field,label in
                         (('project','project'),('model','original model'),('newmodel','destination model'))
                         if data.get(field)]
            if positions:
                item['locator'] = f'Deployment row {row} · ' + ' · '.join(positions) + '.'
                item['notes'].append(item['locator'])
            item['notes'].append('To measure rollout, add eligible calls, switches and returns for the same deployment and period.')
        require(not cols, 'Keep charges in a separate table from deployment, routing or quality records.')
        return role, [d for row,d in lines]
    if not profile and offset:
        facts = statements.preamble(index, sheet[:offset], fields, standalone=standalone and len(sheets) == 1)
        for field in fields:
            if statements.fact_name(field) in facts:
                for row, d in lines:
                    if d.get(field):
                        statements.check_fact(facts, field, d[field], f'Sheet {index}, row {row}')
    if role == 'invoice' and len(lines) > 2 and lines[0][1]['type']=='total':
        matches = [n for n,d in lines[1:] if c.same_record(d, lines[0][1])]
        if len(matches) == 1:
            item['notes'].append(f'Row {lines[0][0]} repeats the control on row {matches[0]}. Checked once.')
            lines = lines[1:]
        else:
            # A front-loaded invoice control is still a check, never a
            # charge. Require a single invoice and a unique printed total.
            invoice = c.first(fields, c.INVOICE)
            require(invoice is not None and not any(d['type']=='total' for _,d in lines[1:])
                    and lines[0][1].get(fields[invoice])
                    and all(d.get(fields[invoice]) == lines[0][1][fields[invoice]] for _,d in lines),
                    'Check the opening amount against a single matching total below the lines.')
            item['notes'].append(f'Row {lines[0][0]} states the total before the detail for one invoice.')
            lines.append(lines.pop(0))
        prepared[index] = True
    if role == 'reported' and not profile and 'linetype' in fields and c.first(fields,c.ID) is not None:
        # Usage columns can accompany a real line ledger. Require explicit
        # charge kinds and identifiers, not just an amount on a meter report.
        if all(d['type'] in c.SUMMARY or (d.get(fields[c.first(fields,c.ID)]) and
               c.key(d.get('linetype','')) in ('charge','tax','credit','discount','subscription',
                                                'adjustment','refund','setup')) for _,d in lines):
            role = 'invoice'
            item['role'] = LABEL[role]
    if not profile:
        require(not set(fields) & {'sign','debitcreditindicator','direction','debitcredit','drcr','costbasis','basis','pricebasis','pricingbasis','billingbasis','accountingbasis','chargebasis'},
                'Separate pricing bases and export a single signed charge column.')
    # An explicit monetary unit applies to the entire selected column.
    # Never assume that a blank unit inherits the one above it.
    unit_fields = set(fields) & {'amountunit','costunit','moneyunit','currencyunit','amountunits',
                                 'costunits','moneyunits','currencyunits','unit','units'}
    require(not any(f.endswith(('denom','denomination','multiplier','factor','divisor','scale','unitfactor','priceunit',
                                'priceunits','scalefactor','monetaryunit')) for f in fields),
            'A scale column could change the total. Specify the amount unit in the charge heading.')
    monetary = []
    for unit_field in sorted(unit_fields):
        units = {c.key(d[unit_field]) for _,d in lines}
        if units & {'credits','credit','tokens','token','requests','request','seats','seat','hours','hour','calls','call','gb'}:
            require('quantity' in fields or 'usagequantity' in fields,
                    'These may be usage units. Separate quantities from monetary amounts.')
        if unit_field in ('unit','units') and all(
                u.isdigit() or u in {'','request','requests','tokens','token','seat','seats','credits',
                                     'credit','calls','call','gb','hours','hour','each','count','units',
                                     '1ktokens','1mtokens','1000tokens','1000000tokens'} for u in units):
            continue
        if len(units) == 1 and next(iter(units)) in ('uscent','uscents','usdcent','usdcents'):
            code = profile['currency'] if profile else c.first(fields,c.CURRENCY)
            require(code is not None and all(d[fields[code]].upper() == 'USD' for _,d in lines),
                    'US cents need USD on every line, including totals.')
            units = {'cents'}
        require(len(units)==1 and next(iter(units)) in
                ('minor','minorunit','minorunits','cent','cents','major','majorunit','majorunits'),
                'Specify one amount unit on every row. Use major units, minor units or cents.')
        monetary.append(next(iter(units)))
    require(len(monetary) <= 1, 'Use a single amount unit column.')
    if monetary:
        require(not any(suffix in ('usd?', 'cents-usd') for _,suffix in cols.values()),
                'Keep a single consistent unit label for this table.')
        require(not profile or monetary[0].startswith('major'),
                'This cloud layout expects cost in major units. Check the scale.')
        unit = monetary[0]
        for column, (label, suffix) in list(cols.items()):
            if unit.startswith('major'):
                require(not suffix.startswith(('minor','cent')), 'Conflicting amount units.')
            else:
                require(not suffix or suffix.startswith(unit[:4]), 'Conflicting currency or units.')
                cols[column] = (label,unit)
    for i in cols:
        require(not any(ch in sheet[offset][1][i] for ch in '$€£¥%¢'),
                f'Column {c.letter(i)} needs a currency code and explicit monetary units.')
    if any(key in fields for key in ('linetype','type','kind','chargetype','linekind','chargekind','itemtype')):
        require(sum(key in fields for key in ('linetype','type','kind','chargetype','linekind','chargekind','itemtype')) == 1,
                'Use one line type column for checks, charges and credits.')
    require(profile or not set(fields) & {'amountpaid','pricepaid','paidamount','amountdue','balancedue','paymentamount'},
            'Separate the amounts paid or due from the charges for this period.')
    require(profile or not set(fields) & {'lineitemunblendedcost','costinbillingcurrency','costinpricingcurrency'},
            'Use the full cloud cost header including the billing currency and reporting basis.')
    require(profile or len(set(fields) & set(c.CURRENCY)) <= 1, 'Identify one billing currency column.')
    require(not any(d['type'] in c.SETTLEMENT for _, d in lines)
            or (role == 'invoice' and all(label not in ('listcost','gross','listprice','pretaxcost')
                                           for label,unit in cols.values())),
            'Separate estimated costs from payments and balances.')
    if (len(cols)==2 and {label for label,_ in cols.values()}=={'netamount','listprice'}
            and not set(fields) & {'discount','tax','rebate','adjustment','fee','credit'}
            and (all(d['type'] in ('service','fixed') for _,d in lines)
                 or all(d['type'] == 'credit' and d.get('originalinvoiceid') and d.get('invoiceid')
                        and d['originalinvoiceid'] != d['invoiceid'] for _,d in lines))):
        cols = {i:spec for i,spec in cols.items() if spec[0]=='netamount'}
        item['notes'].append('The net amount is the line cost. List price is a reference only.')
    layout = None if offset or unit_fields or prepared or paired or partitions else _layout(fields, cols, lines, index, header, role)
    match = memory.get(layout) if layout and len(candidates) == len(sheets) else None
    reused = match in LAYOUT and match in fields and 'amount' not in choices
    if reused:
        # Verify even the unselected alternative remains a usable amount.
        try:
            currency = fields[c.first(fields,c.CURRENCY)]
            for i, spec in cols.items():
                c.candidates(lines, fields, {i:spec}, currency, {})
        except (Invalid, Question):
            reused = False
    if reused:
        choices = dict(choices, amount=str(fields.index(match)))
    independent = None
    if paired:
        idx, summary, (off, labels, _, _, _) = paired[1]
        control = _records(summary[off+1:], labels, 'invoice', None)
        independent = statements.control(paired[1], control, choices)
    ledger = c.summarize(lines, fields, cols, profile, choices, weights=weights,
                         independent_total=independent)
    if reused and any(diff for g in ledger['groups'].values() for _,_,_,diff in g['checks']):
        # A previous mapping is a convenience, never permission to ignore a new discrepancy.
        c.summarize(lines,fields,cols,profile,{k:v for k,v in choices.items() if k != 'amount'})
    if ledger['field'].startswith(('gross','list','pretax','unblended','reported')) or 'rate' == ledger['field']:
        role = 'reported'
        item['role'] = LABEL[role]
    for text in ledger['notes']:
        if heading_currency and text.startswith('Amount '):
            text = text.split(' · currency ')[0] + ' · currency from the invoice heading'
        if (paired or unlinked) and not partitions and text.startswith('Row '):
            text = f'Sheet {index} · {text}'
        item['notes'].append(text)
    if paired:
        require(role=='invoice', 'A reported price cannot establish the statement amount.')
        statements.attach(ledger, paired[1], control, item['notes'], choices)
        detail_ids = partitions or [index]
        item['notes'].append('Counted details on sheet ' + ', '.join(map(str,detail_ids)) +
                             f'. Sheet {idx} contributes checks only.')
    if unlinked:
        error, summary_entry = unlinked
        require(role == 'invoice' and len(ledger['groups']) == 1, str(error))
        _partial(ledger, summary_entry, choices, item, error)
        raise error
    if partitions or prepared:
        ledger['joined'] = True
    if layout and len(sheets) == 1:
        item['layout'] = dict(key=layout,value=ledger['field'],reused=reused)
    if role == 'reported' and not profile and operational.role(fields) == 'usage':
        ledger['usage'] = [d for row,d in lines if d['type'] not in c.SUMMARY]
    return role, ledger


def _bounds(result, ledger):
    grain = ledger['grain']
    if ledger['dated'] or (grain and grain[0] in c.BILLING and not grain[1]
                           and all(d.get(grain[0]) for d in ledger['rows'])):
        result.update(from_date=ledger['low'].isoformat(), to_date=ledger['high'].isoformat())


def _partial(ledger, summary, choices, item, error):
    index, sheet, (off, labels, _, _, _) = summary
    code, group = next(iter(ledger['groups'].items()))
    total = group['total']
    amount = fmt(total, code)
    caption = f'in detail lines · {ledger["dates"]} · {code}'
    message = f'{amount} in detail lines. Sheet {index} is separate. {error}'
    fact = dict(total=display(total), currency=code, reconciled=False, caption=caption, detail=message)
    _bounds(fact, ledger)
    item.update(partial=fact, error=message)
    item['notes'].append(f'Sheet {index} excluded from the sum. {error}')
    if (not error.review or 'account' in group or any(gap for *_,gap in group['checks'])
            or 'from_date' not in fact or fact['from_date'][:7] != fact['to_date'][:7]):
        return
    # Even a provisional, user-labelled comparison needs complete, non-
    # conflicting scope and independently readable printed controls.
    try:
        records = _records(sheet[off+1:], labels, 'invoice', None)
        control = statements.control(summary, records, {})
    except Invalid:
        return
    if not control or control[0] != code:
        return
    if choices.get('association') == 'review':
        note = (f'Your association for review only. The lines total {amount}. '
                f'Sheet {index} prints {fmt(control[1], code)} in current charges. '
                'Invoice identity and amount due remain unverified.')
        fact.update(association='user', detail=note)
        item.update(error=note)
        item['notes'].append(note)
    else:
        item['question'] = dict(key='association', text='Do the invoice ID and printed number refer to the same bill?',
            why=message, options=[dict(value='review', label='Compare for review only',
            detail='Your answer cannot verify the amount due or save a mapping.')])


def _balance(result, group, code, ledger, gap, settled, checks):
    account = group['account']
    due = account['amount due'][1]
    carry = group['carry']
    result.update(caption=('in new charges' if settled else 'in charge lines') + ' · ' +
                  ledger['dates'] + ' · ' + code, printedDue=display(due))
    if 'unallocated' in group:
        # Without account activity, a difference between two economic bases
        # is unexplained. It is not a known error in the current charge total.
        diff = group['unallocated']
        result.update(due_authority='printed only', balance_difference=display(diff))
        location = ledger.get('balance_location', f"Row {account['amount due'][0]}")
        result['facts'].append(f'{location} · printed due {fmt(due,code)}. '
                               f'Charge lines less printed due {fmt(diff,code)}. No opening balance or payments supplied.')
        if not gap:
            result['bridge'] = [dict(label='New charges' if settled else 'Charge lines',
                                     amount=fmt(group['total'],code)),
                                dict(label='Printed due · unverified',amount=fmt(due,code))]
            result['detail'] = (f'The printed balance differs from the lines by {fmt(abs(diff),code)}. '
                                'Ask for the opening balance and payment history before relying on the amount due.')
            return
    if gap:
        _, which, printed, _ = checks[-1][1]
        label = 'amount due' if which == 'amount due' else 'subtotal' if 'subtotal' in which else 'charges'
        expected = printed + gap
        explanation = ''
        if (label == 'amount due' and carry > 0 and 'previous balance' in account
                and not {'payment','current payment'} & account.keys()):
            explanation = f'Adding {fmt(carry,code)} from an earlier bill gives {fmt(expected,code)} due. '
        start = explanation + 'That' if explanation else f'The calculated {label} of {fmt(expected,code)}'
        result.update(residual=display(gap), detail=(
            f'{start} differs from the printed {which} by {fmt(abs(gap),code)}. Check the statement.'))
        return
    if not settled and len(account) == 1:
        result.update(due_authority='printed only', detail=(
            'The lines match the printed amount due. No separate subtotal, opening balance or payments to check.'),
            bridge=[dict(label='Charge lines', amount=fmt(group['total'], code)),
                    dict(label='Printed due · unverified', amount=fmt(due, code))])
        return
    result["due"] = display(due)
    if 'current payment' in account and 'previous balance' in account:
        detail = f'{fmt(due,code)} due. The payment applies to this period. The prior balance is {fmt(account["previous balance"][1],code)}.'
    elif carry > 0 and 'previous balance' in account and 'payment' not in account:
        detail = f'The {fmt(due,code)} due includes {fmt(carry,code)} left from an earlier bill.'
    else:
        detail = f'{fmt(due,code)} due after the balance and payment entries shown.'
    if not settled:
        detail += ' No separate current-charge total to check.'
    result['detail'] = detail
    result['bridge'] = [{'label':label.capitalize(), 'amount':fmt(value,code)}
                        for label,(row,value) in account.items() if label != 'amount due']
    result['bridge'].extend([dict(label='New charges' if settled else 'Charge lines',amount=fmt(group['total'],code)),
                             dict(label='Amount due',amount=fmt(due,code))])


def _describe(result, ledger, reported):
    groups = ledger['groups']
    result['facts'].append('Dates describe the supplied rows only. Missing days stay unknown.')
    result['facts'].append('No individual attribution. A shared account can cover several people.')
    if len(groups) != 1:
        result.update(title='Separate currencies.',caption=ledger['dates'],
                      detail=' · '.join(fmt(groups[k]['total'], k) + ' ' + k for k in sorted(groups)))
        return
    code, g = next(iter(groups.items()))
    n = g['total']
    # Show the most local mismatch before its consequences in an invoice
    # total or balance. Keep coordinates tied to the original control index.
    checks = [(i, check) for i, check in enumerate(g['checks']) if check[-1]]
    checks.sort(key=lambda pair: pair[1][1] == 'group subtotal')
    gap = checks[-1][1][-1] if checks else None
    settled = g['statement'] is not None and gap is None and not reported
    result.update(title=fmt(n,code), total=display(n), currency=code, reconciled=settled,
                  caption=('billed' if settled else 'reported cost' if reported else 'in imported lines')
                          + ' · ' + ledger['dates'] + ' · ' + code)
    if gap:
        result['discrepancies'] = [
            dict(label=ledger.get('control_locations',{}).get(idx,f'Row {row}') + f' · printed {k}',
                 amount=fmt(printed,code), calculated=fmt(printed+diff,code),
                 difference=fmt(abs(diff),code), relation='above' if diff > 0 else 'below')
            for idx,(row,k,printed,diff) in checks]
    if settled and g['services'] >= 2 and 0 < g['leader'][0] <= g['parts']['service']:
        top, row = g['leader']
        service = g['parts']['service']
        share = (200 * top + service) // (2 * service)
        result['driver'] = dict(
            amount=fmt(top,code), row=row,
            reason=f'Row {row} accounts for about {share}% of {fmt(service,code)} in service charges.',
            next='Check that row in your export. Add an earlier statement to compare periods.')
    if 'account' in g:
        require(not reported, 'A cost report cannot verify an account balance.')
        _balance(result, g, code, ledger, gap, settled, checks)
        return
    if gap:
        which = checks[-1][1][1]
        result['detail'] = f'Lines are {fmt(abs(gap),code)} {"above" if gap > 0 else "below"} the printed {which}. Check the invoice.'
        result['residual'] = display(gap)
    elif reported:
        basis = ('list prices' if ledger['field'].startswith('list') else
                 'gross costs' if ledger['field'].startswith('gross') else 'reported costs')
        result['detail'] = f'These are {basis}. Check the invoice for the amount billed.'
    elif settled:
        parts = g['parts']
        extra = []
        for key in ('credit','discount','tax','setup','adjustment'):
            if parts.get(key):
                x = parts[key]
                extra.append(fmt(abs(x) if key == 'credit' else x,code) + (' in ' + key if key != 'credit' else (' in credits' if x < 0 else ' credit reversal')))
        result['detail'] = ('Includes ' + ' and '.join(extra) + '. ' if extra else '') + 'The statement matches exactly.'
    else:
        result['detail'] = 'No statement total to check. These are the supplied charges only.'
    if not ledger['dated']:
        result['facts'].append('Service dates are incomplete or use a different time basis. No whole-period comparison.')


def _compare(result, bills):
    parts = []
    for bill in bills:
        info = dict(facts=[])
        _describe(info, bill, False)
        parts.append(info)
    result.update(title='Files reviewed separately.',
                  detail='These exports may overlap. Check the invoice references and dates. No combined total.')
    result['facts'].extend(x['title'] + ' · ' + x['caption'] for x in parts)
    # Distinct unbilled extracts can be summed only with disjoint service days,
    # unique line keys, a shared source and no competing statement or amendments.
    if all(b['dated'] and b['grain']==bills[0]['grain'] and len(b['groups']) == 1 and not next(iter(b['groups'].values()))['checks']
           for b in bills) and all(a['high'] < b['low'] for a,b in zip(bills,bills[1:])):
        lines = [row for b in bills for row in b['rows']]
        sources = {(d.get('provider') or d.get('vendor'), d.get('account'),d.get('accountid'),
                    d.get('workspace'), d.get('billingaccountid'),d.get('currency')) for d in lines}
        if (len(sources)==1 and next(iter(sources))[0] and len({b['field'] for b in bills})==1
                and len({d['lineid'] for d in lines if d['lineid']})==len(lines)
                and not any(set(d) & {*c.INVOICE,'revision'} for d in lines)):
            code = lines[0]['currency']
            amount = sum(b['groups'][code]['total'] for b in bills)
            result.update(title=fmt(amount,code), total=display(amount), currency=code, reconciled=False,
                          caption='in imported lines · '+c.period(bills[0]['low'],bills[-1]['high'])+' · '+code,
                          detail='Separate service dates and line IDs. No statement total to check.')
            return
    if any('printedDue' in x for x in parts):
        return
    if len(bills) != 2 or not all(x.get('reconciled') for x in parts):
        return
    a,b = bills
    if not (a['dated'] and b['dated'] and a['high'] < b['low'] and a['grain'] == b['grain']
            and not (a['invoices'] & b['invoices']) and a['scope'] == b['scope'] and a['scope'] and all(any(k) for k in a['scope']) and
            a['field'] == b['field'] and parts[0]['currency'] == parts[1]['currency']):
        return
    code = parts[1]['currency']
    gap = b['groups'][code]['total'] - a['groups'][code]['total']
    _describe(result,b,False)
    if 'driver' in result:
        result['driver']['next'] = 'Check this row against the earlier statement. Prices and quantities can both change.'
    change = fmt(abs(gap),code) + (' more' if gap > 0 else ' less') if gap else 'The same amount'
    result['detail'] = f'{change} than the {parts[0]["title"]} statement for {a["dates"]}. Demand may differ.'


def review(files, choices=None, memory=None, *, original=None, saved=None, crosswalk=None, workspace_scope=None):
    """Return only safe claims plus a private document for the existing comparison gate."""
    require(0 < len(files) <= 12 and sum(map(len,files)) <= tables.MAX_BYTES, 'Use up to 12 files, 16 MB combined.')
    choices, memory = choices or {}, memory or {}
    result = dict(items=[], title='Check one detail.', caption='', detail='', facts=[], ready=True)
    sources = defaultdict(list)
    seen = {}
    count = 0
    for i, raw in enumerate(files):
        item = dict(role='File',notes=[])
        result['items'].append(item)
        digest = sha256(raw).digest()
        if digest in seen:
            item.update(role='Duplicate',notes=[f'Same as file {seen[digest]+1}. Excluded.'])
            continue
        seen[digest] = i
        try:
            tables.checkpoint()
            role, parsed = _parse(raw, choices.get(str(i),{}), memory, item, standalone=len(files)==1, crosswalk=crosswalk, workspace_scope=workspace_scope)
            count += parsed['count'] if isinstance(parsed,dict) else len(parsed)
            require(count <= 100_000, 'Use at most 100,000 records across all attachments.')
            sources[role].append(parsed)
        except Question as e:
            item['question'] = e.data
            result['ready'] = False
        except Invalid as e:
            if 'Separate evidence · adds no charges.' in item['notes']:
                item.update(role='File', notes=[])
            item.setdefault('error', str(e))
            if 'checked_lines' in item:
                result.update(title='Charges checked.', detail=item.pop('checked_lines'))
            from .settlement import Mismatch
            if isinstance(e, Mismatch):
                item.update(role='Invoice', notes=[str(e), 'No balance confirmed. Correct the source and replace this file.'])
                result.update(conflict=e.kind, title='Check the ' + {
                    'product':'line price','payable':'balance','invoice':'invoice number',
                    'account':'account number'}.get(e.kind, 'statement') + '.')
            if isinstance(e, statements.ConflictingTotals):
                result['conflict'] = 'printed_totals'
            if isinstance(e, invoice_identity.Conflict):
                result['conflict'] = 'invoice_reference'
            if 'partial' in item:
                result['partial'] = item.pop('partial')
            result['ready'] = False
    if sources['statement']:
        result.update(sources['statement'][0]['view'])
        return result, None
    bills = sources['invoice']
    costs = sources['reported']
    if not result['ready']:
        if any(item.get('failure') for item in result['items']):
            result['operation'] = dict(critical=True, summary='A previously passing critical case now fails.',
                                       detail='Review the affected checks before assessing the rollout.',
                                       facts=[i['failure'] for i in result['items'] if i.get('failure')])
        result['detail'] = 'Your other files stay here while you check this one.' if len(files)>1 else result['detail']
        return result, None
    if sources['separate']:
        result.update(title='Separate bills.', detail='Each invoice was checked separately. No combined balance.',
                      sections=[entry for group in sources['separate'] for entry in group['sections']])
        if len(files) > 1:
            result.update(ready=False, detail='Keep a workbook with separate bills on its own.')
            result['items'][0]['error'] = result['detail']
        return result, None
    if len(bills) > 1:
        _compare(result, sorted(bills,key=lambda b: b['low'] or c.date.min))
    elif bills or costs:
        if len(costs) > 1 and not bills:
            result.update(title='Separate reports.',detail='Costs stay separate. Check for overlapping exports.')
        else:
            _describe(result,(bills or costs)[0], not bills)
            if bills:
                _bounds(result, bills[0])
    if costs and bills:
        result['facts'].append('Cost reports are separate. Only the invoice lines contribute to the bill.')
    attachments = {}
    for role in ('usage','deployment','routing','quality'):
        if sources[role]:
            attachments[role] = [r for rows in sources[role] for r in rows]
    for cost in costs:
        if cost.get('usage'):
            attachments.setdefault('usage',[]).extend(cost['usage'])
    if not attachments and not bills and not costs:
        raise Invalid('Add a bill or operational records.')
    if not attachments:
        return result, None
    if (len(bills) == 1 and len(bills[0]['groups']) == 1
            and not bills[0].get('joined') and not any('account' in g for g in bills[0]['groups'].values())):
        attachments['invoice'] = bills[0]['rows']
    op, follow = operational.assess(attachments, original, saved, reconciled=result.get('reconciled'))
    if len(attachments.get('deployment',[])) == 1 and 'routing' not in attachments:
        locator = next((x['locator'] for x in result['items'] if 'locator' in x), None)
        if locator:
            op['facts'].append(locator)
        op['facts'].append('Use the same deployment ID and period for eligible calls, switches and returns.')
    findings = [x['failure'] for x in result['items'] if 'failure' in x]
    if len(sources['quality']) == 1 and findings:
        op['detail'] = findings[0] + ' ' + op['detail']
    result['operation'] = op
    if not bills and not costs:
        result.update(title='Records only.', detail='No charges included.')
    return result, follow
