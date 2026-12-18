"""Bounded, in-memory table decoding. Cells are untrusted, never display text."""
from collections import Counter
import csv
import io
import json
import re


MAX_BYTES = 16_000_000
MAX_ROWS = 100_032  # room for headings and checks around 100,000 records
MAX_COLUMNS = 128
MAX_CELLS = 2_000_000
MAX_LENGTH = 4096
SIZE = 'Split the export into smaller tables with fewer rows and columns.'
FORMAT = 'Export the table as UTF-8 CSV, TSV, values-only XLSX or flat JSON.'
VALUES = 'Remove formulas and external links. Export a values-only XLSX or CSV.'
FLAT = 'Use flat JSON records with unique keys, one per line or in a rows array.'
CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u061c\u200b-\u200f'
                     r'\u202a-\u202e\u2060-\u206f\ud800-\udfff\ufeff]')


class Invalid(ValueError):
    """Only fixed remediation messages may cross the preview boundary."""


def _check(ok, hint=FORMAT):
    if not ok:
        raise Invalid(hint)


def _validate(value):
    _check(len(value) <= MAX_LENGTH, 'Shorten long cells or remove unrelated text columns.')
    _check(not CONTROL.search(value), 'Remove hidden control characters and export as UTF-8.')
    if value.lstrip().startswith(('=', '@', '+', '-')):
        _check(re.fullmatch(r'[+-](?:[\d., %$€£¥\u00a0]+)?', value.strip()), VALUES)


class _Budget:
    """Count implied empty columns and repeated references to shared strings too."""
    def __init__(self):
        self.rows = self.cells = self.chars = 0

    def add(self, output, number, cells):
        self.rows += 1
        self.cells += len(cells)
        self.chars += sum(map(len, cells))
        _check(self.rows <= MAX_ROWS and self.cells <= MAX_CELLS and
               len(cells) <= MAX_COLUMNS and self.chars <= 32_000_000, SIZE)
        for value in cells:
            _validate(value)
        if any(value.strip() for value in cells):
            output.append((number, cells))


def _decode(data):
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16')
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        return data.decode('cp1252')


def _lines(text):
    for line in io.StringIO(text, newline=''):
        _check(len(line) <= MAX_COLUMNS * (2 * MAX_LENGTH + 4), SIZE)
        yield line


def _separator(text):
    # A title or an unquoted decimal comma can mislead a first-line guess.
    scores = {}
    for sep in (',', '\t', ';'):
        widths = Counter()
        reader = csv.reader(_lines(text), delimiter=sep, strict=True)
        try:
            for index, row in enumerate(reader):
                if len(row) > 1:
                    widths[len(row)] += 1
                if index >= 63:
                    break
        except csv.Error:
            pass
        if widths:
            scores[sep] = (sum(widths.values()), max(widths.values()))
    _check(scores)
    best = max(scores.values())
    _check(list(scores.values()).count(best) == 1,
           'Use one separator throughout the table and quote fields containing it.')
    return max(scores, key=scores.get)


def _csv(text):
    directive = re.match(r'(?i)sep=([,;\t])(?:\r\n?|\n)', text)
    sep = directive[1] if directive else _separator(text)
    reader = csv.reader(_lines(text), delimiter=sep, strict=True)
    if directive:
        next(reader)
    output, budget = [], _Budget()
    number = reader.line_num + 1
    for row in reader:
        budget.add(output, number, row)
        number = reader.line_num + 1
    return output


def _object(pairs):
    record = dict(pairs)
    _check(len(pairs) == len(record) <= MAX_COLUMNS, FLAT)
    return record


def _records(text):
    # Bound container allocations *before* json.loads, including adversarial
    # scalar arrays and deeply nested input. The decoder checks actual syntax.
    stack, quoted, fields, objects = [], False, 0, 0
    for token in re.finditer(r'"|\\.|[][{},]', text):
        char = token[0]
        if char == '"':
            quoted = not quoted
        elif not quoted and char in ('[', '{'):
            objects += 1
            stack.append(1)
            _check(len(stack) <= 3 and objects <= MAX_ROWS + 2, FLAT)
        elif not quoted and char in (']', '}'):
            _check(stack, FLAT)
            stack.pop()
        elif not quoted and char == ',':
            fields += 1
            _check(stack and fields <= MAX_CELLS, FLAT)
            stack[-1] += 1
            _check(stack[-1] <= MAX_ROWS, SIZE)

    def decode(raw):
        return json.loads(raw, object_pairs_hook=_object, parse_float=str,
                          parse_int=str, parse_constant=lambda _: _check(False, FLAT))

    try:
        records = decode(text)
    except json.JSONDecodeError:
        for i, line in enumerate(_lines(text), 2):
            _check(i <= MAX_ROWS, SIZE)
            if line.strip():
                yield i, decode(line)
        return
    if isinstance(records, dict):
        records = records['rows'] if set(records) == {'rows'} else [records]
    _check(isinstance(records, list) and len(records) < MAX_ROWS, FLAT)
    yield from enumerate(records, 2)


def _json(text):
    columns, output, budget = {}, [], _Budget()
    for number, record in _records(text):
        _check(isinstance(record, dict) and record, FLAT)
        for key in record:
            _check(key.strip(), FLAT)
            columns.setdefault(key, len(columns))
        _check(len(columns) <= MAX_COLUMNS and
               (len(output) + 2) * len(columns) <= MAX_CELLS, SIZE)
        cells = [''] * len(columns)
        for key, value in record.items():
            _check(value is None or isinstance(value, (str, bool)), FLAT)
            if value is not None:
                cells[columns[key]] = str(value).lower() if isinstance(value, bool) else value
        budget.add(output, number, cells)
    for _, row in output:
        row.extend([''] * (len(columns) - len(row)))
    if output:
        header = []
        budget.add(header, 1, list(columns))
        return header + output
    return []


def read(data: bytes) -> list[tuple[int, list[tuple[int, list[str]]]]]:
    """One-based sheet and source row numbers. JSON reserves row 1 for keys."""
    _check(isinstance(data, bytes) and data)
    _check(len(data) <= MAX_BYTES, 'Split files larger than 16 MB before importing.')
    _check(not data.startswith((b'%PDF', b'\x89PNG', b'\xff\xd8', b'\xd0\xcf')), FORMAT)
    try:
        text = _decode(data)
        rows = _json(text) if text.lstrip().startswith(('[', '{')) else _csv(text)
        _check(rows)
        return [(1, rows)]
    except Invalid:
        raise
    except (csv.Error, ValueError, RecursionError):
        raise Invalid(FORMAT) from None
