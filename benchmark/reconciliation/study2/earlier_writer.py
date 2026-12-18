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
    extras: tuple
    heading: str = ''
    decimal: str = '.'
    negative: str = '-'
    repeat: bool = False
    shared: bool = False
    serial: bool = False
    order: str = 'source'


# Distinct source systems. Extra dimensions are non-monetary export metadata.
# "x" and "y" are per-system columns. No benchmark labels in source data.
LAYOUTS = (
    Layout('Metering', 'date period x project line y kind amount currency invoice account revision memo',
           'Amount', (('Meter family','Compute'),('Service channel','Batch'))),
    Layout('Accounts journal', 'account invoice revision period date line x kind y currency amount project memo',
           'Net amount', (('Journal','Operations'),('Posting group','Digital services')),
           'Purchasing journal', ',', '()'),
    Layout('Purchase register', 'x invoice period date revision y project account line currency amount kind memo',
           'Line total', (('Order reference','PO-311'),('Cost centre','R&D')),
           'Purchase order allocations', repeat=True),
    Layout('Operations', 'project account period date x y invoice revision line kind amount currency memo',
           'Billed cost', (('Workstream','Research, Internal'),('Shift','Overnight')),
           'Operations recharge detail', '.', 'tail', True),
    Layout('Activity', 'invoice revision account line period date x kind project y currency amount memo',
           'Amount', (('collection','General'),('batch_tag','Evening'))),
    Layout('Consumption', 'x y account project invoice revision line kind date period amount currency memo',
           'Cost', (('pool','Shared'),('pipeline','Production'))),
    Layout('Licences', 'period date invoice revision account x line kind y project amount currency memo',
           'Line total', (('Licence group','Workspace'),('Access pool','General')),
           'Workspace subscriptions', serial=True),
    Layout('AP postings', 'account x y invoice revision line date period kind currency amount project memo',
           'Net amount', (('Book','Local'),('Batch reference','GL-310')),
           'Accounts payable', repeat=True, shared=True),
    Layout('Hosting', 'project x invoice line account revision period date y kind amount currency memo',
           'Billed cost', (('Region','Central'),('Operation group','Hosted services')),
           serial=True, shared=True),
    Layout('Studio', 'invoice x revision y account project period date currency kind line amount memo',
           'Amount', (('Campaign group','Studio'),('Production team','Creative')),
           'Production statement', repeat=True),
    Layout('Royalties', 'invoice revision account project line period date kind currency amount x y memo',
           'Net amount', (('Catalogue','Internal'),('Distribution','Private')),
           'Rights management statement', shared=True, serial=True),
    Layout('Overheads', 'x period date y account project invoice revision kind line amount currency memo',
           'Amount', (('Division','Computing'),('Allocation centre','Applications')),
           'Overhead distributions', ',', 'tail', shared=True),
    Layout('Procurement', 'invoice revision project account period date line kind x y currency amount memo',
           'Line total', (('Agreement','Framework'),('Buyer group','Software')),
           'Purchases by agreement', '.', '()', True),
    Layout('Service register', 'line invoice revision x y account period date project currency amount kind memo',
           'Net amount', (('Reference group','Operating'),('Service area','Analytics')),
           decimal=',', negative='()', shared=True),
    Layout('Customer activity', 'account invoice revision line x y period date project kind amount currency memo',
           'Amount', (('Channel','Self-service'),('Fulfilment','Online')),
           'Customer activity report', order='summary', shared=True),
    Layout('Fund allocations', 'project x y period date account invoice revision line kind currency amount memo',
           'Line total', (('Fund','General'),('Portfolio','Infrastructure')),
           'Fund activity', repeat=True, serial=True, order='reverse'),
    Layout('Team details', 'x project y line invoice revision account period date kind amount currency memo',
           'Billed cost', (('Team','Labs'),('Work package','Core')),
           'Team statement', order='rotate', shared=True, serial=True),
    Layout('Billing journal', 'period date account invoice revision line x kind project amount currency y memo',
           'Amount', (('Origin','Subscriptions'),('Ledger group','Domestic')),
           'Subscription accounting', ',', 'tail', repeat=True, order='summary'),
    Layout('Clusters', 'invoice revision period date line account project x y kind amount currency memo',
           'Net amount', (('Cluster group','Standard'),('Compute tier','Default')),
           order='reverse', shared=True, serial=True),
    Layout('Project activity', 'account project period date y x line invoice revision currency amount kind memo',
           'Cost', (('Plan group','Development'),('Contract type','Direct')),
           'Project consumption', '.', '()', shared=True, order='rotate'),
    Layout('Charge register', 'line kind period date project account invoice revision x y amount currency memo',
           'Amount', (('Record source','Direct'),('Processing desk','HQ')),
           'Charge register', serial=True, repeat=True, order='summary'),
    Layout('Cost distribution', 'x y project invoice revision line period date kind account amount currency memo',
           'Net amount', (('Segment','Shared services'),('Business unit','Products')),
           'Business unit analysis', ',', '()', order='reverse', shared=True),
    Layout('Developer services', 'invoice account revision period date x line y project currency kind amount memo',
           'Billed cost', (('Environment','Staging'),('Deployment group','Regional')),
           'Developer account activity', repeat=True, order='rotate', shared=True, serial=True),
    Layout('Purchasing units', 'project period date x account y currency amount invoice revision line kind memo',
           'Line total', (('Purchasing group','Operations'),('Contract series','Platform')),
           'Buying group report', order='summary', serial=True),
)
HEAD = dict(account='Account ID', invoice='Invoice ID', period='Service month',
            date='Service date', revision='Revision', project='Project', line='Line ID',
            kind='Line type', currency='Currency', memo='Memo')
# Independent account summary generators, not a copy of the detail schema.
SUMMARY = (
    'invoice revision account period date kind currency amount project line x memo',
    'account period date invoice revision line project kind amount currency y memo',
    'kind invoice revision period date account currency amount line project memo',
    'period date currency kind amount account invoice revision line project memo',
)
SUMMARY_TITLES = ('Statement', 'Account balance', 'Invoice summary', 'Closing statement')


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
    if style == 'typed' or (d >= 4 and d not in (11, 12, 13, 17, 19, 21)):
        assert d >= 4
        return Numeric(raw)
    sign = raw.startswith('-')
    whole, point, fraction = raw.lstrip('-').partition('.')
    if style != 'minor' and point and len(fraction) == 3 and len(whole) <= 3:
        fraction += '0'   # A plain, deliberately unambiguous value.
    if point and len(fraction) == 2 and len(whole) > 3 and d in (1, 11, 13, 17, 21):
        space = '\u202f' if d in (1, 17) else '\u00a0'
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
    if layout.order == 'summary':
        return sorted(ids, key=lambda i: tables[i]['role'] != 'summary')
    if layout.order == 'reverse':
        return ids[::-1]
    if layout.order == 'rotate':
        return ids[1:] + ids[:1]
    return ids


def _sheet(data, n, d, file, s):
    layout = LAYOUTS[d]
    t = data['tables'][n]
    role = t['role']
    rows = t['rows']
    summary = role == 'summary'
    name = (SUMMARY_TITLES[d % 4] if summary else
            'Credit advice' if role == 'credit' else layout.name)
    if len(data['tables']) > 1:
        name += ' ' + str(s)
    columns = (SUMMARY[d % 4] if summary else layout.columns).split()
    if not summary and d in (15, 18, 20, 22) and n % 2:
        columns = columns[3:] + columns[:3]
    # Some journals expose a single coding dimension, others expose a
    # hierarchy. Statement sections carry only their native dimensions.
    if not summary and d in (7, 8, 11, 14, 17, 19, 20, 22):
        columns.remove('y')
    fields = set().union(*(set(row) for row in rows))
    if 'alt' in fields:
        columns.insert(columns.index('amount') + (d % 2), 'alt')
    keys = [key for key in columns if key in fields or key in ('x', 'y', 'memo')]
    if fields - set(keys):
        raise ValueError('Unrendered source key')
    labels = dict(HEAD, x=layout.extras[0][0], y=layout.extras[1][0])
    labels['amount'] = 'Amount' if summary else layout.amount
    if not summary and d in (16, 18, 20, 23) and n % 2:
        labels.update(amount='Line total', kind='Type')
    if data['style'] == 'minor':
        labels['amount'] = 'Amount cents'
    if 'alt' in fields:
        labels.update(amount='Amount A', alt='Amount B')
    headers = [labels[k] for k in keys]
    grid, trace = [], []
    if layout.heading:
        grid.append([name if summary else layout.heading])
        if d in (2, 7, 12, 15, 19, 20, 23):
            grid.append([])
    grid.append(headers)
    header_rows = [len(grid)]
    for i, row in enumerate(rows):
        if layout.repeat and i and i % 4 == 0 and not summary:
            grid.append(headers)
            header_rows.append(len(grid))
        vals = []
        for key in keys:
            if key in ('x', 'y'):
                val = layout.extras[int(key == 'y')][1]
            elif key == 'memo':
                val = data['marker'] if not i else ''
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
        grid[-1][keys.index('amount')] = Fault(rows[-1]['amount'])
    shape = dict(headers=headers, header_row=header_rows[0],
                 repeated=len(header_rows) > 1, title=bool(layout.heading))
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


DELIMS = (',', ';', '\t', ',')
ENC = ('utf-8', 'utf-8-sig', 'utf-16-le', 'utf-8-sig')


def _csv(rows, d, unsafe):
    buf = io.StringIO(newline='')
    csv.writer(buf, delimiter=DELIMS[d], quoting=csv.QUOTE_ALL if d == 3 else csv.QUOTE_MINIMAL,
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

EARLIER_SEED = 'aa0f65da9b35612cff5c99ee7b992a02'
