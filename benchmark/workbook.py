"""Write fictional values-only Office Open XML with stable bytes across systems."""
from io import BytesIO
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZipFile, ZipInfo

SHEET = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PACKAGE = 'http://schemas.openxmlformats.org/package/2006'
MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.'


def col(n):
    """One-based Excel column index."""
    result = ''
    while n:
        n, c = divmod(n - 1, 26)
        result = chr(65 + c) + result
    return result


def worksheet(rows):
    result = []
    for i, row in enumerate(rows, 1):
        cells = []
        for j, val in enumerate(row, 1):
            if val in ('', None):
                continue
            coord = col(j) + str(i)
            if isinstance(val, str):
                cells.append(f'<c r="{coord}" t="inlineStr"><is><t xml:space="preserve">'
                             f'{escape(val)}</t></is></c>')
            else:
                cells.append(f'<c r="{coord}"><v>{val}</v></c>')
        result.append(f'<row r="{i}">{"".join(cells)}</row>')
    return f'<worksheet xmlns="{SHEET}"><sheetData>{"".join(result)}</sheetData></worksheet>'


def workbook(sheets):
    """sheets maps sheet titles to iterables of rows (str or numeric cells)."""
    out = BytesIO()
    with ZipFile(out, 'w') as z:
        def part(path, xml):
            entry = ZipInfo(path, (2024, 1, 1, 0, 0, 0))
            entry.create_system = 3
            z.writestr(entry, ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                               + xml).encode('utf-8'))

        types, refs, tabs = [], [], []
        part('_rels/.rels', f'<Relationships xmlns="{PACKAGE}/relationships">'
             f'<Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/>'
             '</Relationships>')
        for i, (name, rows) in enumerate(sheets.items(), 1):
            path = f'worksheets/sheet{i}.xml'
            part('xl/' + path, worksheet(rows))
            types.append(f'<Override PartName="/xl/{path}" ContentType="{MIME}worksheet+xml"/>')
            refs.append(f'<Relationship Id="rId{i}" Type="{REL}/worksheet" Target="{path}"/>')
            tabs.append(f'<sheet name={quoteattr(name)} sheetId="{i}" r:id="rId{i}"/>')
        part('xl/_rels/workbook.xml.rels', f'<Relationships xmlns="{PACKAGE}/relationships">'
             f'{"".join(refs)}</Relationships>')
        part('xl/workbook.xml', f'<workbook xmlns="{SHEET}" xmlns:r="{REL}">'
             f'<sheets>{"".join(tabs)}</sheets></workbook>')
        part('[Content_Types].xml', f'<Types xmlns="{PACKAGE}/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             f'<Override PartName="/xl/workbook.xml" ContentType="{MIME}sheet.main+xml"/>'
             f'{"".join(types)}</Types>')
    return out.getvalue()
