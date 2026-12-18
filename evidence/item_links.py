"""Join complete sets of catalog, usage and extension rows by exact item ID."""
from . import folio, record_tables, tables
from .charges import require
from .settlement import ADJUSTMENTS, CONTROLS

_ISSUE = 'Provide one invoice and one price, usage and charge for each distinct item ID.'
_ROLES = folio._aliases(header='invoice header statement', totals='totals summary settlement',
                       catalog='catalog price_book contracts', usage='activity usage measurements consumption',
                       amount='extensions amounts charges charge')
_FIELDS = {'catalog': {'description', 'rate'}, 'usage': {'qty', 'internal'}, 'amount': {'amount', 'internal'}}


def _parts(records):
    """Yield role, row and source coordinates. No recursive collection discovery."""
    if len(records) > 1:
        for n, row in records:
            require(isinstance(row, dict) and isinstance(row.get('record'), str), _ISSUE)
            yield _ROLES.get(row['record']), {k:v for k,v in row.items() if k != 'record'}, f'Record {n-1}', {}
        return
    (n, obj), = records
    path = f'Record {n-1}'
    controls = {}
    used = set()
    for key, value in obj.items():
        role = _ROLES.get(key)
        if not role:
            require(folio.field(key) in (*CONTROLS, *ADJUSTMENTS) and isinstance(value, str), _ISSUE)
            controls[key] = value
            continue
        require(role not in used, _ISSUE)
        used.add(role)
        loc = path + '.' + key
        if role in ('header','totals') and isinstance(value, dict) and set(value) != {'columns','rows'}:
            # A contract catalog can sit outside a single statement.
            rest = {}
            for name, part in value.items():
                section = _ROLES.get(name)
                if role == 'header' and section in ('usage','amount') and isinstance(part, (list,dict)):
                    require(section not in used, _ISSUE)
                    used.add(section)
                    for entry in record_tables.items(part, loc + '.' + name):
                        yield section, *entry
                else:
                    rest[name] = part
            yield role, rest, loc, {}
        else:
            for entry in record_tables.items(value, loc):
                yield role, *entry
    if controls:
        yield 'totals', controls, path, {}


def normalize(records):
    if not any(isinstance(obj, dict) and (
            len(records) == 1 and obj.keys() & {'catalog','price_book','contracts'}
            or obj.get('record') == 'catalog') for _, obj in records):
        return None
    summary = {}
    groups = {k:{} for k in _FIELDS}
    invoices = set()
    for role, row, path, overrides in _parts(records):
        tables.checkpoint()
        if role in ('header','totals'):
            require(role not in summary and row and all(isinstance(v, str) for v in row.values()), _ISSUE)
            summary[role] = row, path, role, overrides
            continue
        require(role in groups, _ISSUE)
        values = {}
        locations = {}
        for key, value in row.items():
            field = 'line' if key in ('item','item_id','line_id') else folio.column(key)
            require(field in _FIELDS[role] | {'line'} and field not in values and
                    len(key) <= 64 and isinstance(value, str) and value.strip(), _ISSUE)
            tables._validate(key)
            tables._validate(value)
            values[field] = value
            locations[field] = overrides.get(key, path + '.' + key)
        require(values.keys() == _FIELDS[role] | {'line'}, _ISSUE)
        identifier = values['line']
        require(identifier == identifier.strip() and identifier not in groups[role], _ISSUE)
        if 'internal' in values:
            invoices.add(values['internal'])
        groups[role][identifier] = values, locations, path

    require('header' in summary, _ISSUE)
    ids = [v for k,v in summary['header'][0].items() if folio.field(k) == 'internal']
    require(len(ids) == 1 and invoices == set(ids), _ISSUE)
    if 'totals' in summary:
        require(all(v == ids[0] for k,v in summary['totals'][0].items()
                    if folio.field(k) == 'internal'), _ISSUE)
    catalog, usage, charges = groups['catalog'], groups['usage'], groups['amount']
    require(catalog and catalog.keys() == usage.keys() == charges.keys(), _ISSUE)
    result = list(summary.values())
    for identifier, (product, sources, path) in catalog.items():
        tables.checkpoint()
        units, u, _ = usage[identifier]
        amount, a, _ = charges[identifier]
        row = dict(line_id=identifier, description=product['description'], rate=product['rate'],
                   invoice_id=units['internal'], quantity=units['qty'], amount=amount['amount'])
        origins = dict(line_id=sources['line'], description=sources['description'], rate=sources['rate'],
                       invoice_id=u['internal'], quantity=u['qty'], amount=a['amount'])
        result.append((row, path, 'item', origins))
    return result
