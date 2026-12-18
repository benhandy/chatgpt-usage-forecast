"""Relate complete, explicitly identified worksheet sections. Never search subsets by value."""
from . import charges as c, headings, invoice_identity
from .charges import require


_INVOICE = set(c.INVOICE)
_PERIOD = {'month', 'period', 'servicemonth', 'serviceperiod'}
_START = {'servicedate', 'usagedate', 'serviceperiodstart', 'servicestart'}
_SCOPE = c.ENTITY_KEYS | c.INVOICE_ACCOUNT | {'workspace', 'workspaceid',
          'originalinvoiceid', 'originalinvoicenumber', 'issuer', 'issuerid', 'issuername',
          'billedentity', 'billedentityid', 'billedaccount', 'billedaccountid',
          'subsidiary', 'subsidiaryid', 'documenttype', 'invoicetype', 'invoicereference',
          'originalinvoice', 'supersedesinvoiceid', 'replacesinvoiceid', 'documentrevision',
          'organizationid', 'supplier', 'supplierid'}
# These fields restrict an identified bill. They are not evidence of a
# cross-sheet match, and unkeyed usage may span providers and months.
_DOCUMENT_CONTEXT = (_SCOPE | set(c.BILLING) | {
    'vendor', 'provider', 'vendorid', 'providerid', 'issueversion', 'documentversion',
    'issueid', 'rev', 'statementmonth', 'acct', 'accountref', 'clientaccount',
    'workspaceaccount', 'billingentity', 'printedinvoiceno', 'printedinvoicenumber',
})
_DIMENSIONS = (set(c.DIMENSIONS) - _SCOPE) | {'recordsource','businessunit','ledgergroup'}
_KEYS = _INVOICE | _SCOPE | _PERIOD | set(c.BILLING) | set(c.CURRENCY)


def section(entry):
    _, sheet, (offset, fields, role, profile, cols) = entry
    if role != 'invoice' or profile:
        return role
    idx = c.first(fields, c.KIND)
    if idx is None or len(sheet) - offset > 101:
        return 'detail'
    try:
        labels = {c.kind(cells[idx], None) if idx < len(cells) else None
                  for _, cells in sheet[offset + 1:]}
    except c.Invalid:
        return 'detail'
    return 'summary' if labels and labels <= c.SUMMARY else 'detail'


def vertical(index, sheet):
    """A closed two-column statement. Preserve each signed value in physical column B."""
    if not 3 <= len(sheet) <= 32 or any(len(cells) != 2 for _, cells in sheet):
        return None
    facts, controls = {}, []
    for row, (label, value) in sheet:
        key = c.key(headings.metadata_name(label))
        if key in _KEYS:
            if key in facts or not value.strip():
                return None
            facts[key] = value
            continue
        label = headings.category_name(label)
        if key == 'unpaidpriorbalance':
            label = 'Prior balance'
        try:
            kind = c.kind(label, None)
        except c.Invalid:
            return None
        if kind not in c.SUMMARY or kind == 'subtotal':
            return None
        controls.append((row, label, value))
    if not controls or not _INVOICE & facts.keys() or not facts.keys() & set(c.CURRENCY):
        return None
    fields = ['type', 'amount', *facts]
    rows = [(None, fields)] + [(row, [label, value, *facts.values()]) for row, label, value in controls]
    return index, rows, (0, fields, 'invoice', None, {1: ('amount', '')})


def horizontal(index, sheet):
    """Pivot a closed, single invoice summary. Keep actual amount coordinates."""
    if len(sheet) != 2 or len(sheet[0][1]) != len(sheet[1][1]):
        return None
    (header, labels), (row, values) = sheet
    facts, controls = {}, []
    for pos, (label, value) in enumerate(zip(labels, values)):
        key = c.key(headings.metadata_name(label))
        if key in _KEYS and key not in facts and value.strip():
            facts[key] = value
            continue
        if key not in {'invoicetotal','currentcharges','newcharges','amountdue','amountpayable',
                       'balancedue','openingbalance','previousbalance','priorbalance',
                       'paymentreceived','paymentappliedtopriorbalance','paymentappliedtocurrentinvoice'}:
            return None
        controls.append((pos, label, value))
    if not controls or not _INVOICE & facts.keys() or not facts.keys() & set(c.CURRENCY):
        return None
    fields = ['type', 'amount', *facts]
    lines = [(header, fields)] + [(row, [label, value, *facts.values()]) for _, label, value in controls]
    cols = {c.kind(label, None): c.letter(i) for i, label, _ in controls}
    pivot = _Pivot(lines)
    pivot.locations = cols
    return index, pivot, (0, fields, 'invoice', None, {1: ('amount', '')})


class _Pivot(list):
    pass


def fact_name(field):
    if field in c.CURRENCY:
        return 'currency'
    if field in c.BILLING:
        return 'billingmonth'
    if field in _PERIOD:
        return 'period'
    return field


def check_fact(facts, field, value, where):
    name = fact_name(field)
    if field in _SCOPE | _INVOICE:
        require(value == value.strip(), f'{where} needs exact identifiers without surrounding spaces.')
    if field in ('documenttype', 'invoicetype'):
        require(c.key(value) in ('invoice', 'taxinvoice', 'finalinvoice'),
                f'{where} needs a final invoice. Review credits, corrections and drafts separately.')
    value = value.strip()
    if name == 'currency':
        value = value.upper()
    if name in ('period','billingmonth'):
        require(len(value) == 7, f'{where} needs a service month in YYYY-MM format.')
        value = c.day(value, None, where)[0].isoformat()[:7]
    label = ('invoice identifier' if field in _INVOICE else 'service month' if name == 'period'
             else 'currency' if name == 'currency' else 'revision' if 'revision' in name or 'version' in name
             else 'billing month' if name == 'billingmonth'
             else 'provider' if field in ('provider','providerid','vendor','vendorid')
             else 'group' if field in _DIMENSIONS
             else 'issuer' if field in ('issuer','issuername','issuerid','supplier','supplierid')
             else 'account or legal entity')
    require(value and facts.setdefault(name, value) == value,
            f'{where} has a missing or conflicting {label}. Separate the statements.')


def preamble(index, rows, fields, *, standalone=False):
    facts = {}
    for row, cells in rows:
        if not cells:
            continue
        label = cells[0].strip()
        field = c.key(headings.metadata_name(label))
        if field not in _KEYS | _DIMENSIONS | {'chargeperiod'}:
            continue
        # Group metadata cannot silently scope a whole invoice. Require
        # dimensions on the rows so they can be checked on both sides.
        require(len(cells) >= 2 and not any(cells[2:]) and field in _KEYS,
                f'Sheet {index}, row {row} has additional scope. Put the group on each line.')
        if field in _INVOICE:
            # A lone header key can describe one self-contained table only.
            # It cannot bind another sheet or replace an explicit row key.
            require((field in fields or (standalone and not _INVOICE.intersection(fields) and
                                        not (facts.keys() & _INVOICE) - {field}))
                    and c.key(label) not in ('statementid','billingdocumentid'),
                    f'Sheet {index}, row {row} has a competing document identifier.')
        check_fact(facts, field, cells[1], f'Sheet {index}, row {row}')
    return facts


def check_single(index, rows, fields):
    """Single-table controls must not hide a second issuer or original."""
    scope = (_SCOPE - c.INVOICE_ACCOUNT - c.ENTITY_KEYS) | {'billingdocumentid','statementid'}
    if invoice_identity.PAIR <= set(fields):
        scope |= invoice_identity.PAIR
    if _INVOICE.intersection(fields):
        scope |= _DOCUMENT_CONTEXT
        # Provider can be a service dimension on a project allocation.
        # It is never an issuer join. A project must still have a single
        # provider and the table a single explicit invoice and scope.
        if 'project' in fields and 'provider' in fields and set(c.ID).intersection(fields):
            project, provider = fields.index('project'), fields.index('provider')
            allocation = {}
            for n, (row, cells) in enumerate(rows):
                if not n % 1024:
                    c.checkpoint()
                if provider < len(cells) and cells[provider]:
                    key = cells[project] if project < len(cells) else ''
                    require(allocation.setdefault(key, cells[provider]) == cells[provider],
                            f'Sheet {index}, row {row} has a conflicting project provider.')
            if len(allocation) > 1 and '' not in allocation:
                scope -= {'provider'}
    else:
        scope -= {'workspace', 'workspaceid'}
    keys = [(i, field) for i, field in enumerate(fields) if field in scope]
    if not keys:
        return
    facts = {}
    for n, (row, cells) in enumerate(rows):
        if not n % 1024:
            c.checkpoint()
        for i, field in keys:
            if i < len(cells) and cells[i]:
                check_fact(facts, field, cells[i], f'Sheet {index}, row {row}')


def _facts(entry, *, summary=False, standalone=False):
    """Read explicit keys on all charges. An empty subtotal cell is no evidence."""
    index, sheet, (offset, fields, _, _, _) = entry
    keys = [(i, f) for i, f in enumerate(fields) if f in _KEYS]
    currency_count = sum(f in c.CURRENCY for f in fields)
    require(len(fields) == len(set(fields)) and int(not standalone) <= currency_count <= 1,
            f'Sheet {index} needs distinct headings and one currency column.')
    invoice_columns = _INVOICE.intersection(fields)
    require((len(invoice_columns) <= 1 or invoice_columns == invoice_identity.PAIR)
            and not {'statementid','billingdocumentid'} & set(fields),
            f'Sheet {index} has competing identifiers. Keep one invoice identifier.')
    require(not set(fields) & {'chargeperiod'},
            f'Check the additional period on sheet {index}. Use a single service month.')
    if not summary:
        starts = _START.intersection(fields)
        require(len(starts) <= 1 and len(set(c.END).intersection(fields)) <= 1,
                f'Sheet {index} has competing service dates. Keep one service window.')
    kind = c.first(fields, c.KIND)
    identifier = c.first(fields, c.ID)
    facts, seen = preamble(index, sheet[:offset], fields), set()
    for n, (row, cells) in enumerate(sheet[offset+1:]):
        if not n % 1024:
            c.checkpoint()
        where = f'Sheet {index}, row {row}' if isinstance(row, int) else f'Row {row}'
        label = cells[kind] if not summary and kind is not None and kind < len(cells) else ''
        control = c.kind(label, None) in c.SUMMARY
        if control and c.key(label) == 'projectsubtotal':
            require(any(f in ('project', 'projectid') and cell.strip() for f, cell in zip(fields, cells)),
                    f'{where} needs a project for the subtotal.')
        for i, field in keys:
            value = cells[i] if i < len(cells) else ''
            if value or not control or field in c.CURRENCY:
                check_fact(facts, field, value, where)
        if control or summary or identifier is None:
            continue
        line = cells[identifier].strip() if identifier < len(cells) else ''
        require(line and line not in seen,
                f'{where} has a missing or repeated line ID. Check for overlapping exports.')
        seen.add(line)
    require(not ('period' in facts and 'billingmonth' in facts) or facts['period'] == facts['billingmonth'],
            f'Sheet {index} has different service and billing months. Check the period.')
    return facts


class _Partitions(list):
    """Sheet indices plus the public locations of the original column headings."""
    def __init__(self):
        super().__init__()
        self.locations = []


def partition_notes(indices):
    return ['The detail sheets share one invoice and have distinct line IDs.', *indices.locations]


def _schema(fields, signed=False):
    # Only equivalent headings. Do not conflate invoice numbers with IDs,
    # gross with net, or identifiers with account or project names.
    aliases = {'type': 'linetype', 'kind': 'linetype', 'linekind': 'linetype',
               'chargetype': 'linetype', 'lineamount': 'amount', 'linetotal': 'amount'}
    if signed:
        aliases.update(billedcost='amount', billedamount='amount', netamount='amount')
    return [aliases.get(f, fact_name(f)) for f in fields]


def partitions(entries):
    """Join all disjoint project tabs for one bill, or join none."""
    details = [e for e in entries if section(e) == 'detail']
    summaries = [e for e in entries if section(e) == 'summary']
    if len(details) < 2 or len(details) + len(summaries) != len(entries):
        return entries, []
    index, first, match = details[0]
    off, keys = match[:2]
    # Distinct signed line headings are comparable only in a single
    # currency with an independent current-charge check and one amount
    # per service line. Never combine a competing gross, list or unit price.
    signed = (len(summaries) == 1 and bool(_INVOICE.intersection(summaries[0][2][1]))
              and all(len(e[2][4]) == 1 and not next(iter(e[2][4].values()))[1]
                      and c.first(e[2][1], c.KIND) is not None
                      and not any(f.endswith(('unit','units','price','rate')) for f in e[2][1])
                      for e in details))
    shape = _schema(keys, signed)
    mixed = signed and any(set(_schema(e[2][1])) != set(_schema(keys)) for e in details)
    dimension = c.first(keys, ('projectid', 'project', 'department', 'costcenter'))
    identifier = c.first(keys, c.ID)
    if (not _INVOICE.intersection(keys) or identifier is None or
            not all(shape) or len(set(shape)) != len(shape)):
        return entries, []
    groups, identifiers, rows, indices = set(), set(), [], _Partitions()
    identity = None
    normal = 0
    for entry in details:
        idx, sheet, (offset, fields, _, _, cols) = entry
        schema = _schema(fields, signed)
        if len(schema) != len(shape) or set(schema) != set(shape):
            return entries, []
        order = [schema.index(name) for name in shape]
        require(not any(ch in sheet[offset][1][i] for i in cols for ch in '$€£¥%¢'),
                f'Check the currency and amount units on sheet {idx}.')
        facts = _facts(entry, standalone=not summaries)
        if identity is None:
            identity = facts
        if facts != identity:
            return entries, []
        here, memo = set(), True
        kind = c.first(keys, c.KIND)
        for n, (number, cells) in enumerate(sheet[offset+1:]):
            if not n % 1024:
                c.checkpoint()
            require(not any(cells[len(fields):]), f'Sheet {idx}, row {number} exceeds the header.')
            aligned = [cells[i] if i < len(cells) else '' for i in order]
            label = aligned[kind] if kind is not None else ''
            category = c.kind(label, None)
            if mixed and category not in ('service','fixed','credit','tax','discount','adjustment'):
                return entries, []
            if category in c.SUMMARY:
                require(category == 'subtotal' and dimension is not None and aligned[dimension].strip() in here,
                        f'Sheet {idx}, row {number} needs a subtotal for its own project.')
            else:
                line = aligned[identifier].strip()
                require(line not in identifiers,
                        f'Sheet {idx}, row {number} repeats a line ID. Check for overlapping exports.')
                identifiers.add(line)
                memo &= c.key(label) in ('creditmemo', 'creditnote')
                here.add(aligned[dimension].strip() if dimension is not None else '')
            rows.append((f'{number} on sheet {idx}', aligned))
        if not memo:
            normal += 1
            if not here or '' in here:
                if dimension is not None:
                    return entries, []
            require(not groups & here, 'Some sheets cover the same project. Separate overlapping reports.')
            groups.update(here)
        indices.append(idx)
        locations = ', '.join(c.letter(order[i]) for i in match[4])
        indices.locations.append(f'Sheet {idx} · header row {sheet[offset][0]} · amount {locations} · ' +
                                 ('credit memo' if memo else 'distinct project detail' if dimension is not None else 'detail'))
    if not normal:
        return entries, []
    if mixed:
        indices.locations.append('Aligned signed line amounts from differently labeled columns for a statement check.')
    joined = (index, first[:off+1] + rows, match)
    return [joined, *summaries], indices


def linked(entries, *, partitioned=False, crosswalk=None, local=None):
    if len(entries) < 2:
        return None
    roles = [section(e) for e in entries]
    if 'summary' not in roles:
        return None
    require(sorted(roles) == ['detail', 'summary'],
            'The summary has competing sections. Check invoice IDs, accounts, revisions and project overlap.')
    detail, summary = sorted(entries, key=section)
    a, b = detail[2][1], summary[2][1]
    left, right = _facts(detail), _facts(summary, summary=True)
    # Extra dimensions in a summary are scope claims. Verify them against
    # all charge rows before using that control, including for scale.
    for f in sorted(set(b) & _DIMENSIONS):
        if f not in a:
            raise invoice_identity.MissingLink(
                'The summary has an additional group. Include matching detail for that group.')
        for entry in (summary, detail):
            ix, table, (offset, labels, _, _, _) = entry
            col = labels.index(f)
            for n, (row, cells) in enumerate(table[offset+1:]):
                if not n % 1024:
                    c.checkpoint()
                check_fact(left, f, cells[col] if col < len(cells) else '', f'Sheet {ix}, row {row}')
    metric = set(b) == {'metric', 'currency', 'amount'}
    require(left.get('currency') == right.get('currency'),
            'The currencies differ between sheets. Check each currency separately.')
    for field in sorted((left.keys() & right.keys()) - _INVOICE):
        if left[field] != right[field]:
            raise invoice_identity.Conflict(
                'The billing months differ between sheets.' if field == 'billingmonth' else
                'The service months differ between sheets.' if field == 'period' else
                'The issuer, account, entity or revision differs between sheets. Separate the statements.')
    if metric:
        # Legacy three-column workbook control, never an external attachment.
        require(partitioned or right.get('period'),
                'Include the invoice ID on the summary. A matching amount alone cannot identify a bill.')
        require('invoiceid' in a and left.get('invoiceid') and crosswalk is None and local is None,
                'A workbook total needs a single identified invoice.')
        basis = 'Workbook control for the only invoice. The summary carries no independent invoice ID.'
    else:
        basis = invoice_identity.resolve(left, right, crosswalk, local=local)
    for field in sorted(right.keys() - left.keys() - _INVOICE):
        if field == 'period' or (field == 'billingmonth' and left.get('period')):
            # The independent invoice key establishes identity. Compare
            # separate service and billing months after parsing each date.
            continue
        label = ('billing month' if field == 'billingmonth' else
                 'revision' if 'revision' in field or 'version' in field else 'account or entity')
        raise invoice_identity.MissingLink(
            f'The detail lacks a matching {label} field. Include the same field on both sheets.')
    valid_dates = _PERIOD | _START
    if left.get('billingmonth') and left['billingmonth'] == right.get('billingmonth'):
        valid_dates = valid_dates | set(c.BILLING)
    undated = (not set(a + b).intersection(c.DATE + c.END) and left == right and
               len(_INVOICE & left.keys()) == 1 and not {'period', 'billingmonth'} & left.keys()
               and not partitioned and not local and not crosswalk)
    require(undated or valid_dates.intersection(a) and a[c.first(a, c.DATE)] in valid_dates,
            'Supply a service date or service month for each line. A posting date cannot establish the month.')
    index, rows, match = summary
    linked_rows = _Summary(rows, right, left.get('period'), basis)
    linked_rows.undated = undated
    linked_rows.locations = getattr(rows, 'locations', {})
    return detail, (index, linked_rows, match)


class _Summary(list):
    """Keep the scope discovered before numeric parsing for the final date check."""
    def __init__(self, rows, facts, detail_month, basis):
        super().__init__(rows)
        self.facts = facts
        self.detail_month = detail_month
        self.basis = basis


def _controls(entry, lines, choices, independent_total=None, notes=None):
    index, sheet, (offset, fields, role, profile, cols) = entry
    allowed = set(c.KIND) | _KEYS | _DIMENSIONS | {'memo','note','notes','comment','comments',
        'linetotal','lineamount','amount', 'billedamount', 'totalamount', 'invoiceamount',
        'decimalmark', 'decimalseparator', 'decimalsymbol', 'decimalnotation'}
    # Use the same unit interpreter as detail rows. No guessed scale or
    # second price column may become an independent control.
    amount, unit = next(iter(cols.values())) if len(cols) == 1 else ('?', '?')
    require(len(cols) == 1 and amount in allowed and unit in
            ('', 'cent', 'cents', 'minor', 'minorunit', 'minorunits', 'cents-usd')
            and all(f in allowed or i in cols for i, f in enumerate(fields))
            and len(set(fields) & set(c.KIND)) == 1,
            'Use one signed amount column and one line type for the statement summary.')
    cf = fields[c.first(fields, c.CURRENCY)]
    choice = {'numbers': choices['summaryNumbers']} if 'summaryNumbers' in choices else {}
    try:
        i, _, values = c.candidates(lines, fields, cols, cf, choice,
                                    independent_total=independent_total, notes=notes)
    except c.Question as question:
        if question.data['key'] == 'numbers':
            text = question.data['text'].replace('in this file', f'on summary sheet {index}')
            question.data.update(key='summaryNumbers', text=text,
                                 why=f"Summary sheet {index} · " + question.data['why'])
        raise
    require(not any(ch in sheet[offset][1][i] for ch in '$€£¥%¢'),
            f'Check the currency and amount units on sheet {index}.')
    controls = {}
    for (row, d), (currency, n) in zip(lines, values, strict=True):
        k = d['type']
        require(k in c.SUMMARY and k not in controls and k != 'subtotal',
                f'Check the summary on sheet {index}, row {row}. Use one entry per balance or total.')
        controls[k] = (row, n)
    return i, values[0][0], controls


def control(entry, lines, choices):
    """Only a separately resolved current-charge control can constrain a detail reading."""
    if not _INVOICE.intersection(entry[2][1]):
        return None  # A workbook-level check cannot establish a detail scale.
    try:
        _, code, controls = _controls(entry, lines, choices)
    except c.Question:
        return None
    if 'total' in controls:
        return code, controls['total'][1]


class ConflictingTotals(c.Invalid):
    """Two different printed totals cannot both check the same invoice."""


def attach(ledger, entry, lines, notes, choices=None):
    index, sheet, (offset, fields, role, profile, cols) = entry
    # _facts established an exact YYYY-MM on every charge and linked()
    # already matched both billing periods. This proves a billing month,
    # never a service window for deployment or outcome comparisons.
    billing = (sheet.facts.get('billingmonth') and ledger['grain'] and
               ledger['grain'][0] in c.BILLING and ledger['grain'][1] is None)
    require(len(ledger['groups']) == 1 and (sheet.undated or (ledger['dated'] or billing)
            and ledger['low'].month == ledger['high'].month
            and ledger['low'].year == ledger['high'].year),
            'All charge lines need a service date in one month and a single currency. Check missing or conflicting dates.')
    code, g = next(iter(ledger['groups'].items()))
    require('account' not in g, 'Account entries appear on both sheets. Keep one summary.')
    month = None if sheet.undated else ledger['low'].isoformat()[:7]
    facts = sheet.facts
    require(sheet.detail_month in (None, month),
            'The stated service month on the detail sheet differs from the charge dates.')
    require(facts.get('period', month) == month,
            'The summary month differs from the service dates. Check the period on both sheets.')
    independent = (code, g['total']) if not any(d for _, _, _, d in g['checks']) else None
    proof = []
    i, currency, controls = _controls(entry, lines, choices or {}, independent, proof)
    require(currency == code, 'Detail and summary have different currencies.')
    if not _INVOICE.intersection(fields):
        require(len(ledger['invoices']) == 1 and all(d.get('invoiceid') for d in ledger['rows']),
                'A workbook total needs one invoice ID across every charge.')
    basis = sheet.basis
    when = '' if sheet.undated else ledger['low'].strftime('%B %Y')
    if sheet.undated:
        basis += ' Neither sheet supplies a period. This check covers only the identified bill.'
    elif 'billingmonth' in facts:
        require(facts['billingmonth'] == month, 'The billing month differs from the detail dates.')
        basis += f' The statement billing month agrees with the detail for {when}.'
    elif 'period' in facts:
        basis += f' The stated month matches the detail for {when}.'
    else:
        basis += f' The summary has no month. Every detail line places service in {when}.'
    if cols[i][1]:
        basis += ' Converted from the printed minor units before checking.'
    location = f'header row {sheet[offset][0]}' if sheet[offset][0] is not None else 'labels in A'
    columns = ', '.join(sheet.locations.values()) or c.letter(i)
    notes.append(f'Sheet {index} · {location} · amount {columns} · ' + basis)
    notes.extend(f'Summary sheet {index} · {why}' for why in proof)
    start = len(g['checks'])
    if 'total' in controls:
        row, n = controls.pop('total')
        if g['statement'] is not None and g['statement'] != n:
            raise ConflictingTotals(f'The charge total on sheet {index}, row {row} differs from the '
                                    'total in the detail. Ask the issuer which statement is current.')
        g['statement'] = n
        g['checks'].append((row, 'total', n, g['total'] - n))
    if controls:
        g['account'] = controls
        balances = []
        c.settle(g, code, balances)
        notes.extend(f'Sheet {index} · {label}' for label in balances)
    if 'unallocated' in g:
        location = f"Sheet {index} · row {g['account']['amount due'][0]}"
        if 'amount due' in sheet.locations:
            location += ' · column ' + sheet.locations['amount due']
        ledger['balance_location'] = location
    ledger['control_locations'] = {}
    for order, (row, k, n, diff) in enumerate(g['checks'][start:], start):
        loc = f'Sheet {index} · row {row}'
        if k in sheet.locations:
            loc += ' · column ' + sheet.locations[k]
        ledger['control_locations'][order] = loc
        notes.append(f'{loc} · {k} {c.fmt(n,code)} excluded · ' +
                     (f'difference {c.fmt(diff,code)}' if diff else 'exact match'))
    ledger['joined'] = True


def key_columns(index, sheet, match, *, multi):
    """A plausible new namespace is a restriction, never a matching key.

    Within a single export its literal value must stay constant. Never let
    an unclassified bill identifier leak through a partial sheet join.
    """
    offset, fields, _, _, _ = match
    candidates = [i for i,f in enumerate(fields)
                  if f not in _KEYS and f not in c.ID
                  and f.startswith(('invoice','invref','invkey','invid','invno','bill','document','statement'))
                  and f.endswith(('key','id','ref','reference','uid','nbr','number','no','serial'))]
    if not candidates:
        return
    reason = f'Check the document key and scope on sheet {index}. Export one invoice per table.'
    require(not multi, reason)
    scope = _DOCUMENT_CONTEXT | _PERIOD
    for i in set(candidates) | {j for j, f in enumerate(fields) if f in scope}:
        value = None
        for j, (row,cells) in enumerate(sheet[offset+1:]):
            if not j % 1024:
                c.checkpoint()
            require(i < len(cells) and cells[i] and cells[i] == cells[i].strip()
                    and (value is None or value == cells[i]), reason)
            value = cells[i]
