"""Weak comparator, only for trusted benchmark-generated documents."""
import csv
import io
import json
import re
import zipfile
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET


def tables(name, data):
    if name.endswith('.xlsx'):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for sheet in sorted(z.namelist()):
                if not sheet.startswith('xl/worksheets/sheet'):
                    continue
                rows = []
                for r in ET.fromstring(z.read(sheet)).iterfind('.//{*}row'):
                    row = []
                    for c in r:
                        j = 0
                        for a in c.attrib['r'].rstrip('0123456789'):
                            j = 26 * j + ord(a) - 64
                        row.extend([''] * (j - len(row) - 1))
                        row.append(''.join(c.itertext()))
                    rows.append(row)
                yield rows
        return
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = data.decode('utf-16' if data[:2] in (b'\xff\xfe', b'\xfe\xff') else 'cp1252')
    if name.endswith(('.json', '.jsonl', '.ndjson')):
        records = json.loads(text) if name.endswith('.json') else [
            json.loads(line) for line in text.splitlines() if line.strip()]
        if isinstance(records, list) and records:
            keys = list(records[0])
            yield [keys] + [[str(r.get(k, '')) for k in keys] for r in records]
        return
    delimiter = max(',;\t', key=text.count)
    yield list(csv.reader(io.StringIO(text), delimiter=delimiter))


def review(files, choices=None):
    total, seen = Decimal(0), False
    for name, data in files:
        for rows in tables(name.lower(), data):
            if not rows:
                continue
            column = next((i for i, cell in enumerate(rows[0])
                           if re.search('amount|charge|cost|total', cell, re.I)), None)
            if column is None:
                continue
            for row in rows[1:]:
                if len(row) <= column:
                    continue
                try:
                    amount = Decimal(row[column].strip().replace('$', '').replace(',', ''))
                    if amount.is_finite():
                        total += amount
                        seen = True
                except InvalidOperation:
                    pass
    if not seen:
        return {'ready': False, 'items': []}
    return {'ready': True, 'title': f'${total:,f}', 'caption': 'in imported lines · USD',
            'currency': 'USD', 'reconciled': False, 'total': str(total), 'items': []}
