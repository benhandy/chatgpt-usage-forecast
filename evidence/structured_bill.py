"""Bounded traversal of invoice envelopes and record streams."""
from . import folio, tables
from .charges import require, Invalid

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
    doc = folio.Document()

    def visit(obj, path):
        tables.checkpoint()
        require(isinstance(obj, dict) and obj, UNKNOWN)
        line = {}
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
                            isinstance(ref['label'], str) and folio.field(ref['label']), UNKNOWN)
                    require(isinstance(ref['value'], str) and ref['value'].strip(), UNKNOWN)
                    tables._validate(ref['value'])
                    doc.fields.append((folio.field(ref['label']), ref['value'], f'{path}.{label}[{i}].value'))
            elif isinstance(value, dict):
                require(name in {'invoice','statement','billing','header','invoicedetails','account',
                                 'totals','summary','accountsummary','settlement','labentry','line','item'}, UNKNOWN)
                visit(value, path + '.' + label)
            elif isinstance(value, list):
                require(name in {'lines','items','ledger','servicelines','charges','lineitems',
                                 'equipmentandservices','treatmentcharges','usage'} and value, UNKNOWN)
                for i, entry in enumerate(value):
                    visit(entry, f'{path}.{label}[{i}]')
            else:
                require(isinstance(value, str) and value.strip(), UNKNOWN)
                tables._validate(value)
                loc = path + '.' + label
                if name in ('record','recordtype','type') and value.lower() in ('charge','credit'):
                    require('kind' not in line, UNKNOWN)
                    line['kind'] = value.lower(), loc
                elif name in ('record','recordtype'):
                    require(folio.key(value) in {'usage','item','line','invoice','settlement','header','summary'}, UNKNOWN)
                elif folio.field(label):
                    doc.fields.append((role,value,loc))
                else:
                    if name == 'price':
                        role = 'rate'
                    require(role and role not in line, UNKNOWN)
                    line[role] = value, loc
        if line:
            require({'qty','rate','amount','description'} <= line.keys(), UNKNOWN)
            doc.lines.append(line)

    try:
        for number, obj in records:
            visit(obj, f'Record {number-1}')
    except Invalid:
        if not doc.lines and not any(role == 'payable' for role,_,_ in doc.fields):
            return None
        raise
    return doc if doc.lines and any(k == 'payable' for k,_,_ in doc.fields) else None
