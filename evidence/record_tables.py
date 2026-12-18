"""Decode one bounded JSON collection. Field semantics belong to structured_bill."""
from math import isfinite

from . import folio, tables
from .charges import SUPPORTED

_LINKS = {'invoiceref', 'invoicereference', 'statementref', 'statementreference'}


def _check(condition):
    if not condition:
        raise tables.Invalid(tables.FLAT)


def _scalar(value):
    if isinstance(value, str):
        tables._validate(value)
        _check(value.strip())
    else:
        _check(isinstance(value, int) or isinstance(value, float) and isfinite(value))


def money(value):
    """Unpack only explicit money pairs. The invoice reader reconciles the code."""
    _check(isinstance(value, dict) and set(value) in (
        {'currency', 'amount'}, {'currency', 'value'}))
    code = value['currency']
    _check(isinstance(code, str) and code in SUPPORTED)
    key = 'amount' if 'amount' in value else 'value'
    amount = value[key]
    _check(not isinstance(amount, bool))
    _scalar(amount)
    return code, amount, key


def _labels(labels):
    _check(0 < len(labels) <= tables.MAX_COLUMNS)
    seen = set()
    for label in labels:
        _check(isinstance(label, str) and len(label) <= 64)
        tables._validate(label)
        name = folio.key(label) if label.isascii() else label.strip().casefold()
        _check(name and name not in seen)
        seen.add(name)


def fields(value, path):
    """Unpivot one record without overwriting repeated fields."""
    _check(isinstance(value, list) and 0 < len(value) <= tables.MAX_COLUMNS)
    _check(all(isinstance(pair, dict) and set(pair) == {'field', 'value'} for pair in value))
    labels = [pair['field'] for pair in value]
    _labels(labels)
    for pair in value:
        _scalar(pair['value'])
    return ({pair['field']: pair['value'] for pair in value}, path,
            {label: f'{path}[{i}].value' for i, label in enumerate(labels)})


def _record(row, path, overrides):
    _check(isinstance(row, dict))
    _labels(row)
    if 'pricing' in row:
        pricing = row['pricing']
        _check(isinstance(pricing, dict) and set(pricing) == {'quantity', 'rate', 'extension'})
        _check(pricing.keys().isdisjoint(row))
        row = row.copy()
        del row['pricing']
        origin = overrides.pop('pricing', path + '.pricing')
        row.update(pricing)
        _labels(row)
        overrides.update({key: f'{origin}.{key}' for key in pricing})
    additions = {}
    currency = next((k for k in row if folio.field(k) == 'currency'), 'currency')
    for label, value in row.items():
        if isinstance(value, dict) and folio.column(label) in ('rate', 'amount'):
            code, amount, key = money(value)
            origin = overrides.get(label, path + '.' + label)
            if currency in row:
                _check(row[currency] == code)
            elif currency in additions:
                _check(additions[currency] == code)
            else:
                additions[currency] = code
                overrides[currency] = origin + '.currency'
            additions[label] = amount
            overrides[label] = f'{origin}.{key}'
        elif folio.key(label) in _LINKS and isinstance(value, dict):
            _check(len(value) == 1)
            _labels(value)
            _scalar(next(iter(value.values())))
        else:
            _scalar(value)
    if additions:
        row = row | additions
        _labels(row)
    return row, path, overrides


def _with_id(row, identifier, location, overrides):
    _check(isinstance(identifier, str) and identifier == identifier.strip())
    _scalar(identifier)
    _check(isinstance(row, dict) and row)
    _labels(row)
    keys = [k for k in row if folio.column(k) == 'line']
    if keys:
        _check(len(keys) == 1 and keys[0] in overrides and row[keys[0]] == identifier)
    else:
        row = dict(row, line_id=identifier)
        overrides['line_id'] = location + ', key'
    return _record(row, location, overrides)


def _matrix(value, path):
    name = 'rows' if 'rows' in value else 'entries'
    labels, rows = value['columns'], value[name]
    _check(isinstance(labels, list) and isinstance(rows, (list, dict)))
    _labels(labels)
    _check(0 < len(rows) <= tables.MAX_ROWS and len(rows) * len(labels) <= tables.MAX_CELLS)
    keyed = isinstance(rows, dict)
    entries = rows.items() if keyed else enumerate(rows)
    for i, (identifier, row) in enumerate(entries):
        tables.checkpoint()
        _check(isinstance(row, list) and len(row) == len(labels))
        source = f'{path}.{name}, member {i+1}' if keyed else f'{path}.{name}[{i}]'
        overrides = {key: f'{source}[{j}]' for j, key in enumerate(labels)}
        record = dict(zip(labels, row))
        if keyed:
            yield _with_id(record, identifier, source, overrides)
        else:
            yield _record(record, source, overrides)


def _columns(value, path):
    _labels(value)
    count = len(next(iter(value.values())))
    _check(0 < count <= tables.MAX_ROWS and len(value) * count <= tables.MAX_CELLS)
    _check(all(len(column) == count for column in value.values()))
    # Only known vocabulary may appear in public coordinates.
    sources = {label: (f'{path}.{label}' if folio.column(label) else f'{path}, column {j}')
               for j, label in enumerate(value, 1)}
    for i in range(count):
        tables.checkpoint()
        yield _record({key: column[i] for key, column in value.items()}, f'{path}, row {i+1}',
                      {key: f'{source}[{i}]' for key, source in sources.items()})


def items(value, path):
    """Return (private record, safe record location, field location overrides)."""
    _check(isinstance(value, (list, dict)) and 0 < len(value) <= tables.MAX_ROWS)
    if isinstance(value, dict):
        if 'columns' in value or 'rows' in value:
            _check(set(value) in ({'columns', 'rows'}, {'columns', 'entries'}))
            return list(_matrix(value, path))
        if all(isinstance(column, list) for column in value.values()):
            return list(_columns(value, path))
        result = []
        for i, (identifier, row) in enumerate(value.items(), 1):
            tables.checkpoint()
            result.append(_with_id(row, identifier, f'{path}, member {i}', {}))
        return result

    result = []
    pairs = isinstance(value[0], list)
    for i, row in enumerate(value):
        tables.checkpoint()
        location = f'{path}[{i}]'
        result.append(fields(row, location) if pairs else _record(row, location, {}))
    return result
