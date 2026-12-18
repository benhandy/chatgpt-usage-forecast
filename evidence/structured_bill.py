"""Bounded traversal of invoice envelopes and record streams."""
from . import folio, tables
from .charges import require

UNKNOWN = 'Export one itemized invoice with a single settlement and clearly labeled records.'


def extract(raw):
    if not raw[:256].lstrip(b' \r\n\t\xef\xbb\xbf').startswith((b'{', b'[')):
        return None
    text = tables._decode(raw)
    try:
        records = list(tables._records(text, depth=8))
    except (ValueError, RecursionError):
        return None  # the ordinary decoder applies stricter limits
    if not any(isinstance(obj, dict) and any(
            isinstance(v, (dict, list)) or folio.field(k) in ('payable','dispute')
            for k, v in obj.items()) for _, obj in records):
        return None
    if records and isinstance(records[0][1], dict) and 'payable' in {
            folio.field(label) for label in records[0][1]}:
        from .regions import wide

        def register():
            for number, obj in records:
                require(isinstance(obj, dict), UNKNOWN)
                row = []
                for label, value in obj.items():
                    require(isinstance(value, str) and len(label) <= 64, UNKNOWN)
                    tables._validate(label)
                    tables._validate(value)
                    row.append((label,value,f'Record {number-1}.{label}'))
                yield row
        if all(isinstance(v, str) for v in records[0][1].values()):
            doc = wide(register())
            if doc:
                return doc
    doc = folio.Document()

    def visit(obj, path, section=''):
        tables.checkpoint()
        require(isinstance(obj, dict) and obj, UNKNOWN)
        if section in ('items','lines','charges','lineitems','item','line','labentry','usage',
                       'ledger','servicelines','equipmentandservices','treatmentcharges'):
            require(not any(isinstance(v, (dict,list)) for v in obj.values()), UNKNOWN)
        # A summary is a set of controls. Never descend into repeated
        # detail under it, including offsetting charge/credit pairs.
        controls = {'summary','totals','account','settlement','accountsummary','header','invoicedetails'}
        tags = {folio.key(v) for k,v in obj.items() if folio.key(k) in ('record','recordtype','type')
                and isinstance(v,str)}
        if section in controls or tags & (controls | {'invoice'}):
            require(all(not isinstance(v, (dict,list)) or folio.key(k) == 'references' or
                        folio.field(k) == 'dispute' for k,v in obj.items()), UNKNOWN)
        line = {}
        meta = []
        record = ''
        if set(obj) == {'Disputed Line ID','Disputed Amount','Status'}:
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
                visit(value, path + '.' + label, name)
            elif isinstance(value, list):
                require(name in {'lines','items','ledger','servicelines','charges','lineitems',
                                 'equipmentandservices','treatmentcharges','usage','disputes'} and (value or name == 'disputes'), UNKNOWN)
                for i, entry in enumerate(value):
                    visit(entry, f'{path}.{label}[{i}]', name)
            else:
                require(isinstance(value, str) and value.strip(), UNKNOWN)
                tables._validate(value)
                loc = path + '.' + label
                if name in ('record','recordtype','type'):
                    require(not record, UNKNOWN)
                    record = folio.key(value)
                if name in ('record','recordtype','type') and value.lower() in ('charge','credit'):
                    require('kind' not in line, UNKNOWN)
                    line['kind'] = value.lower(), loc
                elif name in ('record','recordtype','type'):
                    require(folio.key(value) in {'usage','item','line','invoice','settlement','header','summary'}, UNKNOWN)
                elif folio.field(label):
                    meta.append((role,value,loc))
                else:
                    if name == 'price':
                        role = 'rate'
                    require(role and role not in line, UNKNOWN)
                    line[role] = value, loc
        if line:
            require(not any(isinstance(v,(dict,list)) for v in obj.values()), UNKNOWN)
            require(record in ('','item','line','charge','credit','usage') and
                    section not in ('disputes','summary','totals','account','settlement','header','accountsummary'), UNKNOWN)
            require(all(k in ('invoice','internal','account','currency','workspace','reference') for k,_,_ in meta), UNKNOWN)
            for k,v,loc in meta:
                require(k not in line, UNKNOWN)
                line[k] = v,loc
            require({'qty','rate','amount','description'} <= line.keys(), UNKNOWN)
            doc.lines.append(line)
        else:
            require(record not in ('item','line','charge','credit','usage') and
                    section not in ('items','lines','charges','lineitems','disputes','labentry','usage',
                                    'ledger','servicelines','equipmentandservices','treatmentcharges','line','item'), UNKNOWN)
        doc.fields.extend(meta)

    for number, obj in records:
        visit(obj, f'Record {number-1}')
    require(len({frozenset(row) for row in doc.lines}) <= 1, UNKNOWN)
    return doc if doc.lines and any(k == 'payable' for k,_,_ in doc.fields) else None
