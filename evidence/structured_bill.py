"""Bounded traversal of invoice envelopes and record streams."""
import re

from . import bill_events, folio, item_links, record_tables, statement_pages, tables
from .charges import require
from .settlement import ADJUSTMENTS

UNKNOWN = 'Export one itemized invoice with a single settlement and clearly labeled records.'


_LISTS = {'items','lines','charges','lineitems','usage','ledger','servicelines',
          'equipmentandservices','treatmentcharges','details','rows','entries','invoicelines',
          'invoiceitems','statementlines','chargedetails','billingitems','lineentries','detail','services'}
_SINGLE = {'item','line','labentry','lineitem','entry','invoiceline','invoiceitem','statementline'}
_ITEMS = _LISTS | _SINGLE
_HEADERS = {'header','metadata','meta','invoiceheader','statementheader','invoicedetails'}
_TOTALS = {'summary','totals','settlement','accountsummary','invoicetotals','balances','footer','balancesummary','balance'}
_DOCUMENTS = {'invoice','statement','billing','bill','document'}
_CONTROLS = _HEADERS | _TOTALS | {'account'}
_TAGS = {'record','recordtype','type','kind','recordkind','rowtype'}
_ITEM_TAGS = _SINGLE | {'usage','charge','credit','detail'}
_LINKS = {'invoiceref','invoicereference','statementref','statementreference'}
_DETAIL = folio._aliases(description='name itemname servicename linedescription chargedescription',
                        amount='linetotalamount extendedlineamount lineextensionamount',
                        qty='invoicedquantity billedquantity', line='entryid itemlineno')
_AMOUNTS = folio._aliases(subtotal='net netamount itemsubtotal linessubtotal subtotalbeforetax',
                          billed='total grandtotal totalincludingtax',
                          tax='taxamount totaltax', paid='totalpayments paymentstotal',
                          prior='balancecarriedin', payable='outstandingamount remainingbalance')


def _identity(value, issue):
    """A reference identifies one bill. Never infer its scope from an account."""
    require(isinstance(value, dict) and len(value) == 1, issue)
    label, reference = next(iter(value.items()))
    role = {'id':'internal','number':'invoice'}.get(folio.key(label), folio.field(label))
    require(len(label) <= 64 and role in ('internal','invoice') and
            isinstance(reference, str) and reference.strip(), issue)
    tables._validate(label)
    tables._validate(reference)
    return role, reference


def _register(records):
    """Only dispatch a flat *item* register. A summary may precede its lines."""
    first = records[0][1]
    if not isinstance(first, dict) or not all(isinstance(v, str) for v in first.values()):
        return None
    roles = {folio.column(label) for label in first}
    if not {'subtotal','payable','prior','paid','amount','description','qty','rate'} <= roles:
        return None
    from .regions import wide

    def rows():
        for number, obj in records:
            require(isinstance(obj, dict), UNKNOWN)
            row = []
            for label, value in obj.items():
                require(isinstance(value, str) and len(label) <= 64, UNKNOWN)
                tables._validate(label)
                tables._validate(value)
                row.append((label,value,f'Record {number-1}.{label}'))
            yield row
    return wide(rows())


def _invoice_columns(first):
    """Recognize invoice-only controls repeated on each flat item."""
    if not isinstance(first, dict) or not all(isinstance(v, str) for v in first.values()):
        return ()
    roles = {folio.field(k) for k in first}
    detail = any((folio.column(k) or _DETAIL.get(folio.key(k))) == 'description' for k in first)
    if (not detail or not {'subtotal','payable','currency'} <= roles
            or not roles & {'invoice','internal'} or roles & {'prior','paid'}):
        return ()
    return tuple(k for k in first if folio.field(k) in {'subtotal','payable',*ADJUSTMENTS})


def _contested(doc, note):
    """Require a unique signed line and agreement with any supplied flags."""
    flagged = [r for r in doc.lines if r.get('disputed', (False,))[0]]
    if doc.disputes or doc.dispute_ids:
        require(not any('disputed' in r for r in doc.lines),
                'Check the dispute annotations against the line flags.')
    if not note and not flagged:
        return
    issue = 'Ask for one flagged line and a note stating whether the full amount is included.'
    require(note and not doc.disputes and not doc.dispute_ids, issue)
    # Match the whole annotation. A negation, partial amount or extra
    # instruction must not be interpreted as evidence of inclusion.
    match = re.fullmatch(r'(?:last original |original )?(?:service|line|item) '
                         r'\(([^(),]+), ([^(),]+)\) fully (?:contested|disputed), '
                         r'included in (?:amount due|balance due)\.?', note[0], re.I)
    require(match, issue)
    description, identifier = match.groups()
    linked = [r for r in doc.lines if 'line' in r and r['line'][0] == identifier
              and r['description'][0] == description]
    require(len(linked) == 1 and (not any('disputed' in r for r in doc.lines) or flagged == linked), issue)
    doc.dispute_ids.append((identifier, linked[0]['amount'][0], note[1]))


def extract(raw):
    if not raw[:256].lstrip(b' \r\n\t\xef\xbb\xbf').startswith((b'{', b'[')):
        return None
    try:
        text = tables._decode(raw)
        records = list(tables._records(text, depth=8))
    except (ValueError, RecursionError):
        return None  # the ordinary decoder applies stricter limits
    events = (statement_pages.normalize(records) or item_links.normalize(records)
              or bill_events.normalize(records))
    if not events and not any(isinstance(obj, dict) and any(
            isinstance(v, (dict, list)) or folio.field(k) in ('payable','dispute','subtotal')
            or _AMOUNTS.get(folio.key(k)) == 'payable'
            for k, v in obj.items()) for _, obj in records):
        return None
    if not events and len(records) > 1:
        require(not any(isinstance(obj, dict) and any(
            isinstance(v, (dict, list)) and (folio.key(k) in _DOCUMENTS or
                (folio.key(k) in _LISTS and len(obj) != 1))
            for k, v in obj.items()) for _, obj in records),
            'Keep each complete invoice and its item collection in one document.')
    register = None if events else _register(records)
    if register:
        return register
    doc = folio.Document()
    first = records[0][1]
    repeated = _invoice_columns(first)
    envelopes = set()

    annotation = []
    denominations = []
    header_currencies = set()

    def visit(obj, path, section='', overrides=None):
        tables.checkpoint()
        issue = f'{path}. {UNKNOWN}'
        require(isinstance(obj, dict) and obj, issue)
        nested = any(isinstance(v, (dict,list)) and folio.key(k) not in _LINKS
                     for k,v in obj.items())
        if section in _ITEMS:
            require(not nested, f'{path}. Keep each item and its amount in one flat record.')
        # A summary cannot contain detail, even offsetting charge/credit pairs.
        tags = [folio.key(v) for k,v in obj.items() if folio.key(k) in _TAGS and isinstance(v,str)]
        require(len(tags) <= 1, issue)
        record = tags[0] if tags else ''
        if record in _HEADERS | _DOCUMENTS and not section:
            require('header' not in envelopes, f'{path}. Keep one header per invoice.')
            envelopes.add('header')
        controls = section in _CONTROLS or record in _CONTROLS | _DOCUMENTS
        if controls:
            require(all(not isinstance(v, (dict,list)) or folio.key(k) in _LINKS | {'references'} or
                        folio.field(k) in {'dispute','subtotal','paid','prior','payable', *ADJUSTMENTS}
                        for k,v in obj.items()), issue)
        names = {folio.key(k) for k in obj}
        description = any(folio.key(k) != 'sku' and (folio.column(k) or _DETAIL.get(folio.key(k)))
                          == 'description' for k in obj)
        item = not controls and (section in _ITEMS or record in _ITEM_TAGS
                                 or not nested and (description or 'sku' in names))
        line = {}
        meta = []
        if set(obj) == {'Disputed Line ID','Disputed Amount','Status'}:
            require(section in ('','disputes'), issue)
            require(all(isinstance(v,str) and v for v in obj.values()) and
                    obj['Status'].lower() == 'disputed, included in amount due', issue)
            for value in obj.values():
                tables._validate(value)
            doc.dispute_ids.append((obj['Disputed Line ID'], obj['Disputed Amount'], path + '.Disputed Amount'))
            return
        if section == 'disputes':
            raise tables.Invalid(issue)
        keyed = 'columns' in obj and 'entries' in obj
        if keyed:
            require(not controls and not item and not doc.lines and 'items' not in envelopes, issue)
            envelopes.add('items')
            matrix = {k:obj[k] for k in ('columns','entries')}
            for entry, origin, positions in record_tables.items(matrix, path):
                visit(entry, origin, 'entries', positions)
        for index, (label, value) in enumerate(obj.items(), 1):
            if keyed and label in ('columns', 'entries'):
                continue
            field_issue = f'{path}, field {index}. Check the field label, value and record type for this invoice.'
            tables._validate(label)
            require(len(label) <= 64, field_issue)
            name = folio.key(label)
            role = folio.column(label)
            # Paths use only vocabulary known to this reader.
            loc = (overrides or {}).get(label, path + '.' + label)
            if name == 'disputed':
                require(item and isinstance(value, bool) and 'disputed' not in line, field_issue)
                line['disputed'] = value, loc
            elif name == 'disputenote':
                require(not item and not annotation and isinstance(value, str), field_issue)
                tables._validate(value)
                annotation.append((value, loc))
            elif name in _LINKS:
                identity, reference = _identity(value, field_issue)
                meta.append((identity, reference, path + '.' + label))
            elif role == 'dispute':
                require(isinstance(value, dict) and set(value) == {'Description','Amount'}, field_issue)
                for part in value.values():
                    require(isinstance(part, str) and part.strip(), field_issue)
                    tables._validate(part)
                doc.disputes.append((value['Description'], value['Amount'], path + '.' + label + '.Amount'))
            elif name == 'references':
                require(isinstance(value, list), field_issue)
                for i, ref in enumerate(value):
                    require(isinstance(ref, dict) and set(ref) == {'label','value'} and
                            isinstance(ref['label'], str) and
                            folio.field(ref['label']) in ('invoice','account','reference','internal'), field_issue)
                    require(isinstance(ref['value'], str) and ref['value'].strip(), field_issue)
                    tables._validate(ref['value'])
                    doc.fields.append((folio.field(ref['label']), ref['value'], f'{path}.{label}[{i}].value'))
            elif isinstance(value, dict) and role in ('subtotal','paid','prior','payable', *ADJUSTMENTS):
                currency, amount, part = record_tables.money(value)
                denominations.append(currency)
                meta.append((role, amount, loc + '.' + part))
            elif name in _LISTS and isinstance(value, (dict, list)):
                require('items' not in envelopes and not doc.lines, field_issue)
                envelopes.add('items')
                for entry, origin, positions in record_tables.items(value, loc):
                    visit(entry, origin, name, positions)
            elif isinstance(value, list) and name in _HEADERS | _TOTALS | _DOCUMENTS:
                group = 'header' if name in _HEADERS else 'document' if name in _DOCUMENTS else 'summary'
                require(group not in envelopes, field_issue)
                envelopes.add(group)
                entry, origin, positions = record_tables.fields(value, loc)
                visit(entry, origin, name, positions)
            elif isinstance(value, dict):
                require(name in _DOCUMENTS | _CONTROLS | _SINGLE, field_issue)
                if name in _DOCUMENTS | _HEADERS:
                    group = 'header' if name in _HEADERS else 'document'
                    require(group not in envelopes, field_issue)
                    envelopes.add(group)
                visit(value, path + '.' + label, name)
            elif isinstance(value, list):
                require(name == 'disputes', field_issue)
                for i, entry in enumerate(value):
                    visit(entry, f'{path}.{label}[{i}]', name)
            else:
                require(isinstance(value, str) and value.strip(), field_issue)
                tables._validate(value)
                if name in _TAGS:
                    require(record in _ITEM_TAGS | _HEADERS | _TOTALS | _DOCUMENTS, field_issue)
                    if record in ('charge','credit'):
                        line['kind'] = record, loc
                elif name == 'number' and (section in _HEADERS | _DOCUMENTS or record in _HEADERS):
                    meta.append(('invoice',value,loc))
                elif name in ('statementid','billid'):
                    meta.append(('internal',value,loc))
                elif not item and name in _AMOUNTS:
                    meta.append((_AMOUNTS[name],value,loc))
                elif folio.field(label):
                    meta.append((folio.field(label),value,loc))
                else:
                    if item and name in _DETAIL:
                        role = _DETAIL[name]
                    elif name == 'hours' and names & {'rate','hourlyrate'}:
                        role = 'qty'
                    elif name == 'hourlyrate' and 'hours' in names:
                        role = 'rate'
                    elif name == 'sku' and description:
                        role = 'asset'
                    require(role and role not in line, field_issue)
                    line[role] = value, loc
        roles = [k for k,_,_ in meta if k != 'reference']
        require(len(roles) == len(set(roles)), issue)
        if line:
            require('items' not in envelopes or section in _LISTS, issue)
            require(not nested and not controls and (not record or record in _ITEM_TAGS), issue)
            require(all(k in ('invoice','internal','account','currency','workspace','reference') for k,_,_ in meta), issue)
            for k,v,loc in meta:
                require(k not in line, issue)
                line[k] = v,loc
            require({'amount','description'} <= line.keys() and ('qty' in line) == ('rate' in line),
                    f'{path}. Include a description and line amount. Keep quantity and unit price together.')
            require(not doc.lines or line.keys() == doc.lines[0].keys(),
                    f'{path}. Keep the same item and invoice fields on each line.')
            if 'currency' in line and any(v.endswith('.currency') for v in (overrides or {}).values()):
                denominations.append(line['currency'][0])
            doc.lines.append(line)
        else:
            require(record not in _ITEM_TAGS and section not in _ITEMS, issue)
        if not line:
            header_currencies.update(v for role,v,_ in meta if role == 'currency')
        doc.fields.extend(meta)

    def finish():
        if denominations:
            require(set(denominations) == header_currencies,
                    'Check the currency on each amount against the invoice currency.')
        _contested(doc, annotation[0] if annotation else None)

    if events:
        for args in events:
            visit(*args)
        finish()
        require(doc.lines, UNKNOWN)
        return doc

    for number, obj in records:
        path = f'Record {number-1}'
        if repeated:
            issue = f'{path}. Check that each item repeats the same invoice fields and printed totals.'
            require(isinstance(obj, dict) and obj.keys() == first.keys() and
                    all(isinstance(v, str) for v in obj.values()), issue)
            # A JSON 1.000 and text "1.000" can denote different scales.
            for label in repeated:
                value = obj[label]
                require(type(value) is type(first[label]) and value == first[label], issue)
                if obj is first:
                    require(value.strip() and len(label) <= 64, issue)
                    tables._validate(label)
                    tables._validate(value)
                    doc.fields.append((folio.field(label),value,path + '.' + label))
            obj = {k:v for k,v in obj.items() if k not in repeated}
        visit(obj, path)
    finish()
    return doc if doc.lines and any(k in ('payable','subtotal') for k,_,_ in doc.fields) else None
