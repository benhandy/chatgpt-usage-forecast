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
    extras: str
    heading: int
    vocabulary: int
    repeat: int = 0
    shared: bool = False
    serial: bool = False
    text_money: bool = False
    decimal: str = '.'
    negative: str = '-'
    order: str = 'last'
    statement: int = 0


# Fields added by the exporting systems are descriptive, with no economic values.
LAYOUTS = (
    Layout('Transit services', 'invoice revision x account line kind amount currency period date project y z memo',
           'Network=Regional|Route class=Express|Zone=Central', 1, 0, text_money=True, decimal=',', order='first'),
    Layout('Print fulfilment', 'x y project line invoice revision kind account period date currency amount z w memo',
           'Press=Digital|Paper stock=Matte, white|Distribution=Local|Job group=Standard',
           3, 1, 3, text_money=True, negative='()'),
    Layout('Rental portfolio', 'project period date invoice revision x account y z line kind currency amount memo',
           'Property group=Offices|Lease class=Commercial|Area=East', 2, 2, text_money=True, negative='tail'),
    Layout('Network traffic', 'account x y line period date z project kind currency amount invoice revision w memo',
           'Service tier=Managed|Traffic class=Voice|Switch group=Primary|Gateway=Domestic',
           1, 3, 5, text_money=True, order='first'),
    Layout('Laboratory services', 'line kind account x y invoice revision project amount currency period date z memo',
           'Department=Testing|Facility=North campus|Request group=General', 1, 4, order='first'),
    Layout('Archive storage', 'period date x account y project z line w kind invoice revision amount currency memo',
           'Vault=Central|Media=Disk|Access tier=Standard|Retention plan=Extended', 1, 5),
    Layout('Facilities', 'project x account invoice revision line period date kind amount currency y z memo',
           'Campus=West|Building=Main|Trade=Maintenance', 1, 1, 3, serial=True, order='first'),
    Layout('Support contracts', 'invoice revision x y account period date z project w line kind amount currency memo',
           'Queue=Business|Service desk=Regional|Coverage=Weekdays|Language=English',
           2, 0, shared=True),
    Layout('Video delivery', 'line x account kind project y period date z invoice revision currency amount memo',
           'Distribution zone=Global|Media type=Video|Channel=On demand', 3, 3, shared=True, serial=True),
    Layout('Dispatch', 'account invoice revision x project line kind currency amount y z w period date memo',
           'Depot=North|Dispatch group=Fleet|Vehicle class=Light|Territory=City', 4, 2, 4, order='first'),
    Layout('Workspaces', 'kind x y line invoice revision account period date project amount currency z w v memo',
           'Site=Centre|Suite=Main|Floor=Ground|Category group=Shared|Access=Standard',
           2, 4, 3, shared=True, serial=True),
    Layout('Equipment service', 'invoice revision account x y line project period date kind z currency amount memo',
           'Asset class=Office|Repair centre=Local|Warranty plan=Extended',
           4, 5, shared=True, text_money=True, decimal=',', order='first'),
    Layout('Freight', 'period date invoice revision project x y z account line currency amount kind w memo',
           'Carrier group=Parcel|Lane=Regional|Freight class=Standard|Dispatch site=Hub',
           1, 2, 3, text_money=True, negative='tail'),
    Layout('Translation', 'x y z line account w v project kind invoice revision period date amount currency memo',
           'Language pair=EN-FR|Format=Digital|Audience=Internal|Review=Standard|Desk=Business',
           3, 0, text_money=True, decimal=',', negative='()'),
    Layout('Meter readings', 'x y account period date invoice revision line project z kind amount currency memo',
           'Utility=Electricity|Grid=Metro|Tariff=Commercial', 2, 3, serial=True, order='first', statement=1),
    Layout('Courier services', 'invoice revision line kind x account period date y z project currency amount w memo',
           'Parcel class=Letter|Route=Urban|Pickup=Scheduled|Delivery=Standard',
           1, 1, 4, shared=True, order='middle', statement=2),
    Layout('Catalogue orders', 'account x invoice revision line y z project w v period date kind currency amount memo',
           'Store=Online|Range=Office|Buying team=Central|Supplier group=General|Channel=Direct',
           4, 0, shared=True, serial=True, statement=3),
    Layout('Managed backups', 'period date project x account line y currency amount kind z invoice revision memo',
           'Storage pool=Active|Destination=Local|Policy=Daily', 1, 5, text_money=True, negative='()', order='first', statement=4),
    Layout('Building access', 'project x y period date line account z invoice revision kind amount currency w memo',
           'District=Business|Tower=West|Entrance=Main|Access group=Staff',
           3, 4, 3, serial=True, order='middle', statement=1),
    Layout('Payment processing', 'x account invoice revision kind line amount currency project y z period date memo',
           'Gateway=Retail|Channel=Online|Settlement group=Local',
           4, 1, 5, shared=True, serial=True, order='first', statement=2),
    Layout('Document delivery', 'line kind period date x y project z w v invoice revision currency amount account memo',
           'Division=Publishing|Output=Digital|Delivery channel=Portal|Audience=Public|Edition=Standard',
           1, 3, shared=True, text_money=True, decimal=',', statement=3),
    Layout('Conference services', 'invoice revision x y line account project kind period date currency amount z w memo',
           'Venue=Hall|Event group=Annual|Booking desk=Local|Service package=Full',
           2, 2, 4, text_money=True, negative='tail', order='middle', statement=4),
    Layout('Directory services', 'period date x y z w v line project account invoice revision amount currency kind memo',
           'Domain=Internal|Cluster=Primary|Directory=Staff|Access role=Member|Region=East',
           3, 5, 4, serial=True, shared=True, order='first', statement=1),
    Layout('Training sessions', 'account project line x invoice revision y z w period date kind currency amount memo',
           'Delivery=Remote|Programme=Skills|Course group=Business|Cohort=Staff',
           4, 0, serial=True, order='last', statement=2),
)

# Independent report vocabularies. All alternatives and minor units remain explicit.
FIELDS = 'invoice account period date line kind amount currency'.split()
WORDS = (
    'Invoice number|Account ID|Billing month|Service date|Line ID|Line type|Amount|Currency',
    'Invoice ID|Account number|Service month|Service date|Line number|Type|Line amount|Currency code',
    'Invoice|Account|Billing period|Usage date|Line ID|Line type|Net amount|Currency',
    'Invoice ID|Billing account|Service period|Service date|Line ID|Type|Billed cost|Currency',
    'Invoice number|Account ID|Service month|Usage date|Line number|Line type|Line total|Currency code',
    'Invoice ID|Account ID|Billing month|Service date|Line ID|Type|Cost|Currency',
)
STATEMENTS = {
    1: ('Invoice totals', 'invoice revision kind currency amount account period date line project memo', 1, 0),
    2: ('Billing statement', 'account period date kind amount currency invoice revision line project x memo', 3, 2),
    3: ('Account summary', 'kind period date account invoice revision currency amount line project x y memo', 2, 1),
    4: ('Statement totals', 'period date invoice revision account kind amount currency line project memo', 1, 5),
}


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
    if style == 'typed' or not layout.text_money:
        assert d >= 4
        return Numeric(raw)
    sign = raw.startswith('-')
    whole, point, fraction = raw.lstrip('-').partition('.')
    if style != 'minor' and point and len(fraction) == 3 and len(whole) <= 3:
        fraction += '0'   # A plain, deliberately unambiguous value.
    if point and len(fraction) == 2 and len(whole) > 3 and d in (0, 11, 13, 17, 20):
        space = '\u202f' if d in (0, 17) else '\u00a0'
        whole = format(int(whole), ',').replace(',', space)
    val = whole + (layout.decimal + fraction if point else '')
    if sign:
        return {'-': '-' + val, 'tail': val + '-', '()': '(' + val + ')'}[layout.negative]
    return val


def _column(i):
    # Zero-based input position.
    return (_column(i // 26 - 1) if i >= 26 else '') + chr(65 + i % 26)


def _order(tables, layout):
    ids = list(range(len(tables)))
    summary = [i for i in ids if tables[i]['role'] == 'summary']
    detail = [i for i in ids if i not in summary]
    if layout.order == 'first':
        return summary + detail
    if layout.order == 'middle':
        return detail[:1] + summary + detail[1:]
    return detail + summary


def _sheet(data, n, d, file, s):
    layout = LAYOUTS[d]
    t = data['tables'][n]
    summary = t['role'] == 'summary'
    rows = t['rows']
    if summary:
        name, cols, header, vocabulary = STATEMENTS[layout.statement or 1]
    else:
        name = 'Credit advice' if t['role'] == 'credit' else layout.name
        cols, header, vocabulary = layout.columns, layout.heading, layout.vocabulary
        if len(data['tables']) > 2:
            name += ' ' + str(n + 1)
    extra = {k: v.split('=', 1) for k, v in zip('xyzwv', layout.extras.split('|'))}
    fields = set().union(*(set(row) for row in rows))
    keys = [k for k in cols.split() if k in fields or k in extra or k == 'memo']
    labels = dict(zip(FIELDS, WORDS[vocabulary].split('|')))
    labels.update(revision='Revision', project='Project', memo='Memo')
    labels.update({k: v[0] for k,v in extra.items()})
    if summary:
        labels['amount'] = 'Amount'
    if data['style'] == 'minor':
        labels['amount'] = 'Amount cents'
    if 'alt' in fields:
        keys.insert(keys.index('amount') + d % 2, 'alt')
        labels.update(amount='Amount A', alt='Amount B')
    if fields - set(keys):
        raise ValueError('Missing export field')
    headers = [labels[k] for k in keys]
    assert len(set(headers)) == len(headers)
    grid, trace = [], []
    if header >= 2:
        grid.append([name])
    if header == 4:
        grid.append([extra['x'][0], extra['x'][1]])
    if header >= 3:
        grid.append([])
    grid.append(headers)
    repeated = False
    ordered = list(enumerate(rows))
    if not summary and layout.order == 'first':
        controls = ('total','prior balance','payment applied to prior balance','amount due')
        ordered.sort(key=lambda item: item[1]['kind'] not in controls)
    for pos, (i, row) in enumerate(ordered):
        if layout.repeat and pos and pos % layout.repeat == 0 and not summary:
            grid.append(headers)
            repeated = True
        vals = []
        for key in keys:
            if key in extra:
                val = extra[key][1]
            elif key == 'memo':
                val = data['marker'] if not pos else ''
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
    shape = dict(headers=headers, header_row=header,
                 repeated=repeated, title=header > 1)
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
    text = '\n'.join(records) + '\n' if nd else '[\n' + ',\n'.join(records) + '\n]'
    if unsafe:
        text += '{"incomplete":'
    return text.encode('utf-8')


DELIMS = (';', ',', '\t', '\t')
ENC = ('utf-8-sig', 'utf-8', 'utf-16-le', 'utf-8')


def _csv(rows, d, unsafe):
    buf = io.StringIO(newline='')
    csv.writer(buf, delimiter=DELIMS[d], quoting=csv.QUOTE_ALL if d == 1 else csv.QUOTE_MINIMAL,
               lineterminator='\n' if d == 0 else '\r\n').writerows(rows)
    text = buf.getvalue() + ('"truncated' if unsafe else '')
    if d == 2:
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
