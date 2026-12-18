"""Decode one bounded JSON collection. Field semantics belong to structured_bill."""
from math import isfinite

from . import folio, tables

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
    for label, value in row.items():
        if folio.key(label) in _LINKS and isinstance(value, dict):
            _check(len(value) == 1)
            _labels(value)
            _scalar(next(iter(value.values())))
        else:
            _scalar(value)
    return row, path, overrides


def _matrix(value, path):
    labels, rows = value['columns'], value['rows']
    _check(isinstance(labels, list) and isinstance(rows, list))
    _labels(labels)
    _check(0 < len(rows) <= tables.MAX_ROWS and len(rows) * len(labels) <= tables.MAX_CELLS)
    for i, row in enumerate(rows):
        tables.checkpoint()
        _check(isinstance(row, list) and len(row) == len(labels))
        source = f'{path}.rows[{i}]'
        yield _record(dict(zip(labels, row)), source,
                      {key: f'{source}[{j}]' for j, key in enumerate(labels)})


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
            _check(set(value) == {'columns', 'rows'})
            return list(_matrix(value, path))
        if all(isinstance(column, list) for column in value.values()):
            return list(_columns(value, path))
        result = []
        for i, (identifier, row) in enumerate(value.items(), 1):
            tables.checkpoint()
            _check(isinstance(identifier, str) and identifier == identifier.strip())
            _scalar(identifier)
            _check(isinstance(row, dict) and row and 'line_id' not in row)
            location = f'{path}, member {i}'
            result.append(_record(dict(row, line_id=identifier), location,
                                  {'line_id': location + ', key'}))
        return result

    result = []
    pairs = isinstance(value[0], list)
    for i, row in enumerate(value):
        tables.checkpoint()
        location = f'{path}[{i}]'
        result.append(fields(row, location) if pairs else _record(row, location, {}))
    return result
