"""Independent value-only statement export writers. No application dependencies."""
import csv
import hashlib
import io
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZIP_STORED, ZipFile, ZipInfo


@dataclass(frozen=True)
class Layout:
    name: str
    columns: str
    amount: str
    dimensions: tuple = ()
    intro: tuple = ()
    money: str = 'numeric'
    shared: bool = False
    serial: bool = False
    page: int = 0
    order: str = 'source'
    first: bool = False


# These source descriptions specify the report structure, not the data scenario.
# A single * expands to a contiguous product hierarchy. A + separates product
# dimensions from the first location or organisation dimension.
LAYOUTS = (
    Layout('Bookkeeping', 'invoice revision account line period date kind project amount currency memo',
           'Amount', money=',-'),
    Layout('Field visits', 'account invoice revision period date * project kind line currency amount memo',
           'Line amount', ('Territory=Valley',), ('Field visits', 'Customer copy'), '.-', page=6),
    Layout('Sign production', 'project * line kind amount currency account invoice revision period date memo',
           'Cost', ('Workshop=East', 'Medium=Vinyl', 'Finish=Matte, clear'), money='.()', first=True),
    Layout('Water supply', 'invoice revision line period date + account project * currency amount kind memo',
           'Amount', ('District=West', 'Network=Municipal', 'Use class=Commercial', 'Plan=Standard'),
           ('Water and sewer services',), ',tail'),
    Layout('Membership', 'invoice revision account period date kind line amount currency project memo',
           'Amount'),
    Layout('Inspections', 'account * project invoice revision period date currency amount line kind memo',
           'Line total', ('Branch=North',), first=True),

    Layout('Internet access', 'invoice revision line kind project period date amount currency account memo',
           'Line amount', shared=True, serial=True),
    Layout('Legal services', 'account period date project invoice revision line kind currency amount memo',
           'Amount', intro=('Monthly legal services',), first=True),
    Layout('Parking', 'account * invoice revision project line period date kind amount currency memo',
           'Cost', ('Garage=Riverfront',), shared=True, page=5),
    Layout('Mail handling', 'period date invoice revision account project * kind line currency amount memo',
           'Line total', ('Mailroom=Central',), ('Mail handling', ''), serial=True),
    Layout('Research access', 'project + period date account invoice revision kind line * amount currency memo',
           'Amount', ('Library=Main', 'Collection=Business'), ('Research access', 'Institutional billing', ''),
           shared=True, serial=True, first=True),
    Layout('Data entry', 'invoice revision account project line kind currency amount period date memo',
           'Billed cost', money=',-'),
    Layout('Safety equipment', 'line invoice revision project account period date * kind amount currency memo',
           'Amount', ('Storehouse=West',), ('Safety equipment', 'Monthly rental statement'),
           '.()', shared=True, page=5),
    Layout('Janitorial', 'account invoice revision period date * line project kind currency amount memo',
           'Line amount', ('Premises=Offices', 'Schedule=Weekdays'),
           ('Janitorial services', 'Contract billing', ''), ',()', first=True),

    Layout('Phone service', 'account period date invoice revision project kind line amount currency memo',
           'Amount', intro=('Monthly voice service',), shared=True, serial=True, order='summary'),
    Layout('Temporary staffing', 'period date account project * invoice revision line kind currency amount memo',
           'Billed cost', ('Office=Downtown',), order='between', page=6),
    Layout('Catering', 'invoice revision + project line period date * kind amount currency account memo',
           'Line amount', ('Kitchen=Main', 'Menu=Business lunch'), ('Catering service', ''),
           shared=True, order='source'),
    Layout('Waste collection', 'account + project * period date invoice revision line kind amount currency memo',
           'Cost', ('Municipality=Riverside', 'Waste stream=Paper', 'Collection=Scheduled'),
           ('Waste collection', 'Recycling division', ''), serial=True, order='reverse'),
    Layout('Audio production', 'project + line invoice revision account period date kind amount currency * memo',
           'Line total', ('Studio=Booth B', 'Programme=Spoken word', 'Mix=Stereo', 'Delivery=Digital'),
           shared=True, order='summary'),
    Layout('Managed desktops', 'account + invoice revision period date line kind * project currency amount memo',
           'Amount', ('Business unit=Sales', 'Platform=Desktop', 'Device class=Notebook',
                      'Support=Business hours', 'Protection=Standard'),
           ('Managed desktop services', 'Service breakdown'), shared=True, serial=True, order='between'),
    Layout('Book binding', 'line project invoice revision account period date kind currency amount memo',
           'Line total', intro=('Binding and finishing', ''), money='.-', order='summary'),
    Layout('Cold storage', 'invoice revision line * account project kind period date amount currency memo',
           'Amount', ('Warehouse=Harbour', 'Chamber=Chilled', 'Packing=Crates'),
           money=',-', shared=True, order='source'),
    Layout('Window cleaning', 'period date invoice revision + account project * kind line amount currency memo',
           'Cost', ('Site=Mill', 'Section=Main building', 'Facade=South', 'Visit=Routine'),
           ('Window cleaning services',), '.tail', order='between', page=5),
    Layout('Bike hire', 'invoice revision account + line kind period date project currency amount * memo',
           'Line amount', ('Station=Pier', 'Fleet=City', 'Frame=Step through', 'Drive=Manual',
                           'Hire plan=Corporate'), serial=True, order='reverse'),
)

HEAD = dict(account='Account ID', invoice='Invoice ID', period='Service month',
            date='Service date', revision='Revision', project='Project', line='Line ID',
            kind='Line type', currency='Currency', memo='Memo')
# Statement templates are selected independently of table position.
STATEMENTS = (
    ('Invoice totals', 'invoice revision account period date kind amount currency project line memo', ()),
    ('Balance detail', 'account invoice revision period date currency kind amount project line memo',
     ('Statement of account',)),
    ('Invoice summary', 'period date kind amount currency invoice revision account project line memo',
     ('Invoice summary', '')),
    ('Statement', 'kind account period date invoice revision line project amount currency memo', ()),
)


class Numeric(str):
    """Canonical base-ten token. JSON and XML write its digits directly."""


class Serial(Numeric):
    """Date with built-in Excel format 14."""


class Fault(str):
    """A local constant formula marks a deliberately invalid attachment."""


def _amount(raw, kind, style, d):
    if raw == '':
        return ''
    layout = LAYOUTS[d]
    if style == 'minor':
        scaled = Decimal(raw) * 100
        assert scaled == scaled.to_integral_value()
        raw = str(int(scaled))
    if style in ('ambiguous_dot', 'ambiguous_comma', 'typed_control'):
        if style == 'typed_control' and kind in ('total', 'amount due'):
            assert d >= 4
            return Numeric(raw)
        return raw.replace('.', ',') if style == 'ambiguous_comma' else raw
    if style == 'typed' or layout.money == 'numeric':
        assert d >= 4
        return Numeric(raw)
    sign = raw.startswith('-')
    whole, point, fraction = raw.lstrip('-').partition('.')
    if style != 'minor' and point and len(fraction) == 3 and len(whole) <= 3:
        fraction += '0'   # A plain, deliberately unambiguous value.
    val = whole + (layout.money[0] + fraction if point else '')
    if sign:
        return {'-': '-' + val, 'tail': val + '-', '()': '(' + val + ')'}[layout.money[1:]]
    return val


def _column(i):
    # Zero-based input position.
    return (_column(i // 26 - 1) if i >= 26 else '') + chr(65 + i % 26)


def _order(tables, layout):
    ids = list(range(len(tables)))
    if layout.order == 'summary':
        return sorted(ids, key=lambda i: tables[i]['role'] != 'summary')
    if layout.order == 'reverse':
        return ids[::-1]
    if layout.order == 'between':
        other = [i for i in ids if tables[i]['role'] != 'summary']
        return other[:1] + [i for i in ids if i not in other] + other[1:]
    return ids


def _sheet(data, n, d, file, s):
    layout = LAYOUTS[d]
    t = data['tables'][n]
    rows = t['rows']
    summary = t['role'] == 'summary'
    labels = HEAD.copy()
    if d in (1, 4, 9, 13, 15, 18, 22):
        labels.update(period='Billing period', kind='Type')
    if d in (2, 7, 10, 12, 16, 19, 23):
        labels.update(invoice='Invoice number')
    if summary:
        name, fields, intro = STATEMENTS[d % 4]
        labels['amount'] = 'Amount'
        dimensions = {}
    else:
        name = 'Credit notes' if t['role'] == 'credit' else layout.name
        fields, intro = layout.columns, layout.intro
        labels['amount'] = layout.amount
        dimensions = {}
        for j, spec in enumerate(layout.dimensions):
            key = f'dim{j}'
            labels[key], dimensions[key] = spec.split('=', 1)
    if len(data['tables']) > 1 and not summary:
        name += ' ' + str(s)
    columns = fields.split()
    extras = list(dimensions)
    if '+' in columns:
        columns[columns.index('+')] = extras.pop(0)
    if '*' in columns:
        j = columns.index('*')
        columns[j:j+1] = extras
    available = set().union(*(r.keys() for r in rows))
    if 'alt' in available:
        columns.insert(columns.index('amount') + int(d % 3 != 0), 'alt')
        labels.update(amount='Amount A', alt='Amount B')
    elif data['style'] == 'minor':
        labels['amount'] = 'Amount cents'
    keys = [k for k in columns if k in available or k in dimensions or k == 'memo']
    assert available | dimensions.keys() | {'memo'} == set(keys)
    headers = [labels[k] for k in keys]
    assert len(headers) == len(set(headers))
    grid = [[title] if title else [] for title in intro]
    grid.append(headers)
    trace, repeated = [], False
    ordered = list(enumerate(rows))
    if layout.first and not summary:
        controls = {'total', 'prior balance', 'payment applied to prior balance', 'amount due'}
        ordered.sort(key=lambda pair: pair[1]['kind'] not in controls)
    for pos, (i, row) in enumerate(ordered):
        if pos and layout.page and pos % layout.page == 0 and not summary:
            grid.append(headers)
            repeated = True
        vals = []
        for key in keys:
            if key in dimensions:
                val = dimensions[key] if row.get('project') else ''
            elif key == 'memo':
                val = data['marker'] if pos == 0 else ''
            else:
                val = row.get(key, '')
                if key in ('amount', 'alt'):
                    val = _amount(val, row.get('kind', ''), data['style'], d)
                elif key == 'date' and layout.serial and val:
                    val = Serial(str((date.fromisoformat(val) - date(1899, 12, 30)).days))
            vals.append(val)
        grid.append(vals)
        trace.append(dict(file=file, sheet=name if d >= 6 else None, sheet_index=s,
                          row=len(grid), table=n, index=i,
                          cells={k: _column(j) + str(len(grid))
                                 for j, k in enumerate(keys) if k in row}))
    if data['style'] == 'unsafe' and s == len(data['tables']) and d >= 6:
        grid[-1][keys.index('amount')] = Fault(ordered[-1][1]['amount'])
    shape = dict(headers=headers, header_row=len(intro) + 1, repeated=repeated, title=bool(intro))
    return name, grid, trace, shape


SS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
PR = 'http://schemas.openxmlformats.org/package/2006/relationships'
OR = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
CT = 'application/vnd.openxmlformats-officedocument.spreadsheetml.'
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
STYLES = f"""<styleSheet xmlns="{SS}">
<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="2"><xf xfId="0" numFmtId="0" fontId="0" fillId="0" borderId="0"/>
<xf xfId="0" numFmtId="14" fontId="0" fillId="0" borderId="0" applyNumberFormat="1"/></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""


def _relationships(entries):
    out = [f'<Relationships xmlns="{PR}">']
    for i, (kind, path) in enumerate(entries, 1):
        out.append(f'<Relationship Id="rId{i}" Type="{OR}/{kind}" Target="{path}"/>')
    return ''.join(out) + '</Relationships>'


def _xlsx(sheets, shared):
    rels, pages, texts = [], [], {}
    uses = 0
    parts = {}
    types = {'xl/workbook.xml': 'sheet.main', 'xl/styles.xml': 'styles'}
    for i, (name, rows) in enumerate(sheets, 1):
        pages.append(f'<sheet sheetId="{i}" name={quoteattr(name)} r:id="rId{i}"/>')
        path = f'worksheets/sheet{i}.xml'
        rels.append(('worksheet', path))
        types['xl/' + path] = 'worksheet'
        cols = max(map(len, rows))
        xml = [f'<worksheet xmlns="{SS}"><dimension ref="A1:{_column(cols-1)}{len(rows)}"/>',
               f'<cols><col min="1" max="{cols}" width="22" customWidth="1"/></cols><sheetData>']
        for r, row in enumerate(rows, 1):
            xml.append(f'<row r="{r}">')
            for c, val in enumerate(row):
                if val == '':
                    continue
                ref = _column(c) + str(r)
                if isinstance(val, Fault):
                    item = f't="n"><f>0+({val})</f><v>{val}</v>'
                elif isinstance(val, Numeric):
                    style = 's="1" ' if isinstance(val, Serial) else ''
                    item = f'{style}t="n"><v>{val}</v>'
                elif shared:
                    uses += 1
                    pos = texts.setdefault(val, len(texts))
                    item = f't="s"><v>{pos}</v>'
                else:
                    item = f't="inlineStr"><is><t xml:space="preserve">{escape(val)}</t></is>'
                xml.append(f'<c r="{ref}" {item}</c>')
            xml.append('</row>')
        parts['xl/' + path] = ''.join(xml) + '</sheetData></worksheet>'
    parts['xl/workbook.xml'] = (f'<workbook xmlns="{SS}" xmlns:r="{OR}"><sheets>'
                                + ''.join(pages) + '</sheets></workbook>')
    rels.append(('styles', 'styles.xml'))
    parts['xl/styles.xml'] = STYLES
    if shared:
        rels.append(('sharedStrings', 'sharedStrings.xml'))
        types['xl/sharedStrings.xml'] = 'sharedStrings'
        parts['xl/sharedStrings.xml'] = (
            f'<sst xmlns="{SS}" count="{uses}" uniqueCount="{len(texts)}">'
            + ''.join(f'<si><t xml:space="preserve">{escape(k)}</t></si>' for k in texts) + '</sst>')
    parts['_rels/.rels'] = _relationships([('officeDocument', 'xl/workbook.xml')])
    parts['xl/_rels/workbook.xml.rels'] = _relationships(rels)
    parts['[Content_Types].xml'] = (
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        + ''.join(f'<Override PartName="/{p}" ContentType="{CT}{typ}+xml"/>' for p, typ in types.items())
        + '</Types>')
    buf = io.BytesIO()
    with ZipFile(buf, 'w') as z:
        for path, body in sorted(parts.items()):
            info = ZipInfo(path, date_time=(2000, 1, 1, 0, 0, 0))
            info.create_system = 0
            info.external_attr = 0x20
            z.writestr(info, (XML + body).encode('utf-8'), compress_type=ZIP_STORED)
    return buf.getvalue()


def _json(rows, nd, unsafe):
    records = []
    for row in rows[1:]:
        fields = [json.dumps(key) + ':' + (val if isinstance(val, Numeric) else json.dumps(val))
                  for key, val in zip(rows[0], row)]
        records.append('{' + ','.join(fields) + '}')
    text = '\n'.join(records) + '\n' if nd else '{"rows":[\n' + ',\n'.join(records) + '\n]}'
    if unsafe:
        text += '{"incomplete":'
    return text.encode('utf-8')


DELIMS = (';', '\t', ',', ';')
ENC = ('utf-16-le', 'utf-8-sig', 'utf-8', 'utf-8')


def _csv(rows, d, unsafe):
    buf = io.StringIO(newline='')
    csv.writer(buf, delimiter=DELIMS[d], quoting=csv.QUOTE_ALL if d == 3 else csv.QUOTE_MINIMAL,
               lineterminator='\n' if d == 2 else '\r\n').writerows(rows)
    text = buf.getvalue() + ('"truncated' if unsafe else '')
    if d == 0:
        text = '\ufeff' + text
    return text.encode(ENC[d])


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def describe(case):
    """Returns one anonymous source and private source map, never a financial judgement."""
    d = case['design']
    data = case['data']
    if not 0 <= d < len(LAYOUTS):
        raise ValueError('Unknown design')
    if d < 6 and len(data['tables']) != 1:
        raise ValueError('Flat formats take exactly one table')
    fmt = 'csv' if d < 4 else 'json' if d == 4 else 'ndjson' if d == 5 else 'xlsx'
    filename = 'export.' + fmt
    sheets, trace, shapes = [], [], []
    grammar = []
    for sheet, n in enumerate(_order(data['tables'], LAYOUTS[d]), 1):
        name, grid, mapped, shape = _sheet(data, n, d, filename, sheet)
        sheets.append((name, grid))
        trace.extend(mapped)
        shapes.append(shape)
        # Remove lexical identities, row counts, order and literal values.
        # Keep representation differences observed in the actual cells.
        body = [row for row in grid[shape['header_row']:] if row != shape['headers']]
        types = []
        for j in range(len(shape['headers'])):
            types.append(sorted({type(row[j]).__name__ for row in body if row[j] != ''}))
        grammar.append((shape['header_row'], shape['repeated'], sorted(types)))
    unsafe = data['style'] == 'unsafe'
    if d < 4:
        blob = _csv(sheets[0][1], d, unsafe)
    elif d < 6:
        blob = _json(sheets[0][1], d == 5, unsafe)
    else:
        blob = _xlsx(sheets, LAYOUTS[d].shared)
    structure = {'format': fmt, 'sheets': shapes}
    if d < 4:
        structure.update(delimiter=DELIMS[d], encoding=ENC[d])
    base = {k: v for k, v in structure.items() if k != 'sheets'}
    if d >= 6:
        base['shared_strings'] = LAYOUTS[d].shared
    base['tables'] = sorted(grammar)
    fingerprint = _sha(json.dumps(base, sort_keys=True, separators=(',', ':')).encode('ascii'))
    exact = _sha(json.dumps(structure, sort_keys=True, separators=(',', ':')).encode('ascii'))
    info = dict(name=filename, sha256=_sha(blob), size=len(blob), format=fmt)
    return filename, blob, dict(files=[info], trace=trace, fingerprint=fingerprint, exact_fingerprint=exact, design=d)


def render(case):
    return describe(case)[:2]


def render_bundle(case, folder, layout_index=None, seed=''):
    """Write the export. Only upstream facts generation uses randomness."""
    if layout_index is not None:
        case = dict(case, design=layout_index)
    name, blob, meta = describe(case)
    target = Path(folder)
    target.mkdir(parents=True, exist_ok=True)
    (target / name).write_bytes(blob)
    return meta
