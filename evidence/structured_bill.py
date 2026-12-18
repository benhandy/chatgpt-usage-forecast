"""Bounded traversal of invoice envelopes and record streams."""
from . import folio, tables
from .charges import require
from .settlement import ADJUSTMENTS

UNKNOWN = 'Export one itemized invoice with a single settlement and clearly labeled records.'


_LISTS = {'items','lines','charges','lineitems','usage','ledger','servicelines',
          'equipmentandservices','treatmentcharges','details'}
_ITEMS = _LISTS | {'item','line','labentry'}
_CONTROLS = {'summary','totals','account','settlement','accountsummary','header','invoicedetails'}
_TAGS = {'record','recordtype','type'}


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
    if (not {'subtotal','payable','currency'} <= roles or not roles & {'invoice','internal'}
            or roles & {'prior','paid'} or not any(folio.column(k) == 'description' or
                                                    folio.key(k) == 'name' for k in first)):
        return ()
    return tuple(k for k in first if folio.field(k) in {'subtotal','payable',*ADJUSTMENTS})


def extract(raw):
    if not raw[:256].lstrip(b' \r\n\t\xef\xbb\xbf').startswith((b'{', b'[')):
        return None
    text = tables._decode(raw)
    try:
        records = list(tables._records(text, depth=8))
    except (ValueError, RecursionError):
        return None  # the ordinary decoder applies stricter limits
    if not any(isinstance(obj, dict) and any(
            isinstance(v, (dict, list)) or folio.field(k) in ('payable','dispute','subtotal')
            for k, v in obj.items()) for _, obj in records):
        return None
    register = _register(records)
    if register:
        return register
    doc = folio.Document()
    first = records[0][1]
    repeated = _invoice_columns(first)
    envelopes = set()

    def visit(obj, path, section=''):
        tables.checkpoint()
        require(isinstance(obj, dict) and obj, UNKNOWN)
        nested = any(isinstance(v, (dict,list)) for v in obj.values())
        if section in _ITEMS:
            require(not nested, UNKNOWN)
        # A summary cannot contain detail, even offsetting charge/credit pairs.
        tags = {folio.key(v) for k,v in obj.items() if folio.key(k) in _TAGS and isinstance(v,str)}
        controls = section in _CONTROLS or tags & (_CONTROLS | {'invoice'})
        if controls:
            require(all(not isinstance(v, (dict,list)) or folio.key(k) == 'references' or
                        folio.field(k) == 'dispute' for k,v in obj.items()), UNKNOWN)
        names = {folio.key(k) for k in obj}
        description = 'name' in names or any(folio.key(k) != 'sku' and folio.column(k) == 'description'
                                             for k in obj)
        item = not controls and (section in _ITEMS or tags & {'line','item','usage','charge','credit'}
                                 or not nested and (description or 'sku' in names))
        line = {}
        meta = []
        record = ''
        if set(obj) == {'Disputed Line ID','Disputed Amount','Status'}:
            require(section in ('','disputes'), UNKNOWN)
            require(all(isinstance(v,str) and v for v in obj.values()) and
                    obj['Status'].lower() == 'disputed, included in amount due', UNKNOWN)
            for value in obj.values():
                tables._validate(value)
            doc.dispute_ids.append((obj['Disputed Line ID'], obj['Disputed Amount'], path + '.Disputed Amount'))
            return
        if section == 'disputes':
            raise tables.Invalid(UNKNOWN)
        for label, value in obj.items():
            tables._validate(label)
            require(len(label) <= 64, UNKNOWN)
            name = folio.key(label)
            role = folio.column(label)
            # Paths use only vocabulary known to this reader.
            if role == 'dispute':
                require(isinstance(value, dict) and set(value) == {'Description','Amount'}, UNKNOWN)
                for part in value.values():
                    require(isinstance(part, str) and part.strip(), UNKNOWN)
                    tables._validate(part)
                doc.disputes.append((value['Description'], value['Amount'], path + '.' + label + '.Amount'))
            elif name == 'references':
                require(isinstance(value, list), UNKNOWN)
                for i, ref in enumerate(value):
                    require(isinstance(ref, dict) and set(ref) == {'label','value'} and
                            isinstance(ref['label'], str) and
                            folio.field(ref['label']) in ('invoice','account','reference','internal'), UNKNOWN)
                    require(isinstance(ref['value'], str) and ref['value'].strip(), UNKNOWN)
                    tables._validate(ref['value'])
                    doc.fields.append((folio.field(ref['label']), ref['value'], f'{path}.{label}[{i}].value'))
            elif isinstance(value, dict):
                require(name in {'invoice','statement','billing','header','invoicedetails','account',
                                 'totals','summary','accountsummary','settlement','labentry','line','item'}, UNKNOWN)
                if name in ('invoice','statement','billing','header'):
                    group = 'header' if name == 'header' else 'document'
                    require(group not in envelopes, UNKNOWN)
                    envelopes.add(group)
                visit(value, path + '.' + label, name)
            elif isinstance(value, list):
                require(name == 'disputes' or (name in _LISTS and value), UNKNOWN)
                if name != 'disputes':
                    require('items' not in envelopes and not doc.lines, UNKNOWN)
                    envelopes.add('items')
                for i, entry in enumerate(value):
                    visit(entry, f'{path}.{label}[{i}]', name)
            else:
                require(isinstance(value, str) and value.strip(), UNKNOWN)
                tables._validate(value)
                loc = path + '.' + label
                if name in _TAGS:
                    require(not record, UNKNOWN)
                    record = folio.key(value)
                if name in _TAGS and value.lower() in ('charge','credit'):
                    require('kind' not in line, UNKNOWN)
                    line['kind'] = value.lower(), loc
                elif name in _TAGS:
                    require(folio.key(value) in {'usage','item','line','invoice','settlement','header','summary'}, UNKNOWN)
                elif name == 'number' and (section in ('header','invoice') or 'header' in tags):
                    meta.append(('invoice',value,loc))
                elif not item and name in ('total','net','netamount'):
                    meta.append(('billed' if name == 'total' else 'subtotal',value,loc))
                elif folio.field(label):
                    meta.append((folio.field(label),value,loc))
                else:
                    if item and name == 'name':
                        role = 'description'
                    elif name == 'hours' and names & {'rate','hourlyrate'}:
                        role = 'qty'
                    elif name == 'hourlyrate' and 'hours' in names:
                        role = 'rate'
                    elif name == 'sku' and description:
                        role = 'asset'
                    require(role and role not in line, UNKNOWN)
                    line[role] = value, loc
        roles = [k for k,_,_ in meta if k != 'reference']
        require(len(roles) == len(set(roles)), UNKNOWN)
        if line:
            require('items' not in envelopes or section in _LISTS, UNKNOWN)
            require(not nested and not controls and record in ('','item','line','charge','credit','usage'), UNKNOWN)
            require(all(k in ('invoice','internal','account','currency','workspace','reference') for k,_,_ in meta), UNKNOWN)
            for k,v,loc in meta:
                require(k not in line, UNKNOWN)
                line[k] = v,loc
            require({'amount','description'} <= line.keys() and ('qty' in line) == ('rate' in line), UNKNOWN)
            doc.lines.append(line)
        else:
            require(record not in ('item','line','charge','credit','usage') and section not in _ITEMS, UNKNOWN)
        doc.fields.extend(meta)

    for number, obj in records:
        path = f'Record {number-1}'
        if repeated:
            require(isinstance(obj, dict) and obj.keys() == first.keys() and
                    all(isinstance(v, str) for v in obj.values()), UNKNOWN)
            # A JSON 1.000 and text "1.000" can denote different scales.
            for label in repeated:
                value = obj[label]
                require(type(value) is type(first[label]) and value == first[label], UNKNOWN)
                if obj is first:
                    require(value.strip() and len(label) <= 64, UNKNOWN)
                    tables._validate(label)
                    tables._validate(value)
                    doc.fields.append((folio.field(label),value,path + '.' + label))
            obj = {k:v for k,v in obj.items() if k not in repeated}
        visit(obj, path)
    require(len({frozenset(row) for row in doc.lines}) <= 1, UNKNOWN)
    return doc if doc.lines and any(k in ('payable','subtotal') for k,_,_ in doc.fields) else None
