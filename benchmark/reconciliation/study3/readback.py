"""Second source decoder restricted to this lab's value-only synthetic files."""
import csv
import io
import json
import re
from datetime import date, timedelta
from decimal import Decimal
from xml.etree import ElementTree as ET
from zipfile import ZipFile


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def pages(blob, fmt, malformed):
    if fmt == 'xlsx':
        with ZipFile(io.BytesIO(blob)) as doc:
            def read(part):
                return ET.fromstring(doc.read('xl/' + part))
            shared = [''.join(s.itertext()) for s in read('sharedStrings.xml')] if (
                'xl/sharedStrings.xml' in doc.namelist()) else []
            formulas = 0
            for i, sheet in enumerate(read('workbook.xml').findall('.//{*}sheet'), 1):
                cells = {}
                page = read(f'worksheets/sheet{i}.xml')
                for c in page.iterfind('.//{*}c'):
                    key, kind = c.get('r'), c.get('t', 'n')
                    check(key not in cells, 'duplicate cell')
                    if c.find('{*}f') is not None:
                        formulas += 1
                    value = c.findtext('{*}v')
                    cells[key] = (shared[int(value)] if kind == 's' else Decimal(value)
                                  if kind == 'n' else ''.join(c.itertext()))
                yield sheet.get('name'), cells
            check(formulas == int(malformed), 'unexpected formula count')
        return
    if fmt in ('json', 'ndjson', 'jsonl'):
        load = lambda s: json.loads(s, parse_float=Decimal, parse_int=Decimal)
        data = load(blob) if fmt == 'json' else [load(s) for s in blob.splitlines()]
        if isinstance(data, dict):
            data = data['rows']
        if not malformed:
            check(all(list(r) == list(data[0]) for r in data), 'inconsistent JSON column order')
        rows = [list(data[0])] + [list(r.values()) for r in data]
    else:
        text = blob.decode('utf-16' if blob.startswith(b'\xff\xfe') else 'utf-8-sig')
        sep = max(',;\t', key=lambda s: max(r.count(s) for r in text.splitlines()))
        rows = csv.reader(io.StringIO(text, newline=''), delimiter=sep, strict=True)
    yield None, {chr(65+c)+str(r): val for r, row in enumerate(rows, 1) for c, val in enumerate(row)}


def audit(case, blob, fmt):
    data, trace = case['data'], case['trace']
    bad = data['style'] == 'unsafe'
    try:
        tabs = list(pages(blob, fmt, bad))
    except (json.JSONDecodeError, csv.Error):
        if bad:
            return 0
        raise
    check(not bad or fmt == 'xlsx', 'expected malformed text')
    wanted = {(i, n) for i, table in enumerate(data['tables']) for n in range(len(table['rows']))}
    seen, origins = set(), set()
    check(any(data['marker'] in cells.values() for _, cells in tabs), 'missing sentinel')
    for link in trace:
        i, n, r = link['table'], link['index'], link['row']
        sheet, cells = tabs[link['sheet_index'] - 1]
        check(sheet == link['sheet'] and (sheet, r) not in origins, 'incorrect coordinate')
        seen.add((i, n))
        origins.add((sheet, r))
        row = data['tables'][i]['rows'][n]
        check(row.keys() == link['cells'].keys(), 'field omitted')
        check(len(set(link['cells'].values())) == len(row), 'coordinates reused')
        for key, expected in row.items():
            ref = link['cells'][key]
            check(re.fullmatch('[A-Z]' + str(r), ref), 'source row')
            value = cells.get(ref, '')
            if key in ('amount', 'alt'):
                typed = isinstance(value, Decimal)
                if data['style'].startswith('ambiguous'):
                    check(not typed and len(value) >= 5 and value[-4] ==
                          ('.' if data['style'].endswith('dot') else ','), 'ambiguous token')
                if data['style'] == 'typed_control':
                    check(typed == (row['kind'] == 'total'), 'typed control')
                if data['style'] == 'typed':
                    check(typed, 'typed money')
                raw = ''.join(str(value).split()).replace(',', '.')
                if raw.startswith('(') and raw.endswith(')'):
                    raw = '-' + raw[1:-1]
                if raw.endswith('-'):
                    raw = '-' + raw[:-1]
                value = Decimal(raw)
                if data['style'] == 'minor':
                    check(any(str(v).endswith('cents') for k, v in cells.items()
                              if k[0] == ref[0]), 'missing cents designation')
                    value /= 100
                expected = Decimal(expected)
            elif key == 'date' and isinstance(value, Decimal):
                value = (date(1899, 12, 30) + timedelta(days=int(value))).isoformat()
            check(value == expected, f"incorrect {key} in {case['id']}")
    check(seen == wanted and len(trace) == len(wanted), 'incorrect source coverage')
    check(set(link['sheet_index'] for link in trace) == set(range(1, len(tabs)+1)), 'unmapped sheet')
    for seq, (sheet, cells) in enumerate(tabs, 1):
        sources = [link for link in trace if link['sheet_index'] == seq]
        header = min(link['row'] for link in sources)-1
        for key in ('amount','alt'):
            cols = {link['cells'][key][0] for link in sources if key in link['cells']}
            if not cols:
                continue
            check(len(cols) == 1, 'moving money column')
            col = cols.pop()
            name = cells[col + str(header)]
            if any('alt' in link['cells'] for link in sources):
                expected = 'Amount A' if key == 'amount' else 'Amount B'
                check(name == expected, 'wrong basis heading')
            if data['style'] == 'minor':
                check(name.endswith('cents'), 'incorrect minor-unit heading')
            traced = {link['cells'][key] for link in sources if key in link['cells']}
            for ref, value in cells.items():
                if ref[0] == col and int(ref[1:]) > header and ref not in traced:
                    check(value in ('', name), 'extra amount outside trace')
    return len(seen)


def shape(blob, fmt):
    """Coarse on-disk grammar shared by old and new. No words or money values retained."""
    tables = []
    for _, cells in pages(blob, fmt, False):
        rows, numeric = {}, set()
        for key, value in cells.items():
            if value != '':
                rows.setdefault(int(key[1:]), []).append((key[0], value))
                if isinstance(value, Decimal):
                    numeric.add(key[0])
        if rows:
            header = max(rows, key=lambda i: len(rows[i]))
            repeated = sum(r == rows[header] for r in rows.values()) > 1
            tables.append((header, len(rows[header]), repeated, len(numeric)))
    if fmt in ('csv', 'tsv'):
        text = blob.decode('utf-16' if blob.startswith(b'\xff\xfe') else 'utf-8-sig')
        fmt = max(',;\t', key=lambda s: max(r.count(s) for r in text.splitlines()))
    elif fmt == 'json':
        fmt += chr(blob.lstrip()[0])
    elif fmt == 'jsonl':
        fmt = 'ndjson'
    return fmt, sorted(tables)
