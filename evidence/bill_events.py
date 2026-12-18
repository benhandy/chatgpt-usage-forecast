"""Decode one explicitly labelled invoice stream without joining partial rows."""
from . import folio, tables
from .charges import require
from .settlement import ADJUSTMENTS, CONTROLS

_ISSUE = 'Keep one invoice header, complete items and clearly labeled balances in this stream.'
_SECTIONS = {'invoice':'header', 'statement':'header', 'header':'header',
             'summary':'totals', 'totals':'totals', 'line':'item', 'item':'item',
             'charge':'item', 'lines':'items', 'items':'items', 'charges':'items'}
_TAGS = {'record', 'recordtype', 'type', 'kind', 'recordkind', 'rowtype'}


def _stream(records):
    if len(records) == 1:
        number, obj = records[0]
        if not isinstance(obj, dict):
            return None
        path = f'Record {number-1}'
        if set(obj) in ({'batch','records'}, {'records'}):
            if 'batch' in obj:
                require(isinstance(obj['batch'], str) and obj['batch'].strip(), _ISSUE)
                tables._validate(obj['batch'])
            key = 'records'
            start = []
        elif len(obj) == 2 and obj.keys() & {'invoice','header','statement'} and obj.keys() & {'events','ledger'}:
            key = next(iter(obj.keys() & {'events','ledger'}))
            start = [({k:v for k,v in obj.items() if k != key}, path)]
        else:
            return None
        require(isinstance(obj[key], list) and obj[key], _ISSUE)
        return start + [(v, f'{path}.{key}[{i}]') for i,v in enumerate(obj[key])]
    if any(isinstance(v, dict) and (
            v.keys() >= {'category','payload'} or v.keys() >= {'section','content'}
            or v.keys() >= {'type','data'} or v.get('record') == 'balance'
            or v.keys() >= {'type','amount'} and isinstance(v['type'], str)
            and folio.field(v['type']) in CONTROLS and not any(folio.column(k) == 'period' for k in v)
            or set(v) == {'charge'} and isinstance(v['charge'], dict)) for _,v in records):
        return [(v, f'Record {n-1}') for n,v in records]
    return None


def _unwrap(obj, path):
    require(isinstance(obj, dict) and obj, _ISSUE)
    for tag, key in (('category','payload'), ('section','content'), ('type','data')):
        if set(obj) == {tag,key}:
            return obj[tag], obj[key], path + '.' + key, {}
    if len(obj) == 1:
        key, value = next(iter(obj.items()))
        require(key in _SECTIONS, _ISSUE)
        return key, value, path + '.' + key, {}
    if 'type' in obj and 'amount' in obj and obj.get('record','balance') == 'balance':
        label = obj['type']
        require(isinstance(label, str) and len(label) <= 64 and
                folio.field(label) in (*CONTROLS, *ADJUSTMENTS), _ISSUE)
        tables._validate(label)
        rest = {k:v for k,v in obj.items() if k not in ('record','type','amount')}
        require(all(folio.field(k) in ('internal','invoice','currency','account') for k in rest), _ISSUE)
        return 'balance', {**rest, label:obj['amount']}, path, {label:path + '.amount'}
    tag = 'record' if 'record' in obj else 'type'
    return obj.get(tag), {k:v for k,v in obj.items() if k != tag}, path, {}


def normalize(records):
    """Use only bounded records from tables._records. Preserve their source order."""
    stream = _stream(records)
    if stream is None:
        return None
    result = []
    seen = set()
    header = {}
    links = set()
    for obj, path in stream:
        tables.checkpoint()
        tag, body, path, overrides = _unwrap(obj, path)
        require(isinstance(tag, str), _ISSUE)
        section = 'totals' if overrides else _SECTIONS.get(tag)
        require(section, _ISSUE)
        group = 'balance' if overrides else section
        require(group in ('balance','item') or group not in seen, _ISSUE)
        seen.add(group)
        require(not {'balance','totals'} <= seen and not {'items','item'} <= seen, _ISSUE)
        grouped = section == 'items'
        if grouped:
            require(isinstance(body, list) and body, _ISSUE)
        for i, row in enumerate(body if grouped else [body]):
            tables.checkpoint()
            require(isinstance(row, dict) and row and not any(folio.key(k) in _TAGS for k in row), _ISSUE)
            ids = {folio.field(k):v for k,v in row.items() if folio.field(k) in ('invoice','internal')}
            require(all(isinstance(v,str) and v.strip() for v in ids.values()), _ISSUE)
            if section == 'header':
                header = ids
            else:
                if section == 'item' or overrides:
                    require(ids, _ISSUE)
                links.update(ids.items())
            if tag == 'charge':
                row = dict(row, record='charge')
            result.append((row, f'{path}[{i}]' if grouped else path, section, overrides))
    require(header and links <= set(header.items()), _ISSUE)
    return result
