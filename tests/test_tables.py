"""Fictional files for the untrusted table reader."""
import json
import unittest

from evidence import tables


class TextTables(unittest.TestCase):
    def test_quotes_titles_sparse_rows_encodings(self):
        text = 'Novembre\r\n\r\nNom;Prix;Info\r\n"Crème; lait";1,23;"deux\nlignes"\r\nA;-1,23;'
        for encoding in ('utf-8', 'utf-8-sig', 'utf-16', 'cp1252'):
            with self.subTest(encoding=encoding):
                self.assertEqual(tables.read(text.encode(encoding)), [(1, [
                    (1, ['Novembre']), (3, ['Nom', 'Prix', 'Info']),
                    (4, ['Crème; lait', '1,23', 'deux\nlignes']), (6, ['A', '-1,23', ''])])])
        self.assertEqual(tables.read(b'sep=,\rA,B\r,0'), [(1, [(2, ['A', 'B']), (3, ['', '0'])])])
        self.assertEqual(tables.read(b'a\tb\nc,d\te,f')[0][1][1], (2, ['c,d', 'e,f']))

    def test_flat_json_numbers_and_missing_fields(self):
        rows = ['{"id":12345678901234567890,"value":0.000000000001,"note":'
                + json.dumps('["}]') + '}', '{"value":null,"check":false}']
        array = '[' + ','.join(rows) + ']'
        for raw in [array, '{"rows":' + array + '}', '\n'.join(rows)]:
            self.assertEqual(tables.read(raw.encode()), [(1, [
                (1, ['id', 'value', 'note', 'check']),
                (2, ['12345678901234567890', '0.000000000001', '["}]', '']),
                (3, ['', '', '', 'false'])])])

    def test_reject_bad_input_without_echo(self):
        for raw in ['{"private":1,"private":1}', '{"private":NaN}', '{"private":[]}',
                    '{"private":"\\ud800"}', '{"private":1}\nnot JSON',
                    '[' * 5000 + 'private', 'private,a\nx,"unterminated', 'a,b\nprivate,  =1',
                    'a,b\nprivate,-cmd', 'a,b\nprivate,\u202e1', 'private\x00,a',
                    '%PDF-private,1', 'private,a;b\nx,1;2', 'private,' * 128,
                    'private,' + 'a' * 4097]:
            with self.subTest(raw=raw[:20]), self.assertRaises(tables.Invalid) as caught:
                tables.read(raw.encode())
            self.assertNotIn('private', str(caught.exception))

    def test_line_limit(self):
        row = b'1,2\n'
        self.assertEqual(len(tables.read(row * tables.MAX_ROWS)[0][1]), tables.MAX_ROWS)
        with self.assertRaises(tables.Invalid):
            tables.read(row * (tables.MAX_ROWS + 1))


def workbook(sheet, *, extra=None, mac=False, strings=None):
    """Small OOXML parts. Tab and relationship order intentionally differ."""
    from io import BytesIO
    from zipfile import ZipFile, ZIP_DEFLATED

    parts = {
        'xl/workbook.xml': f'''<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
          <workbookPr date1904="{int(mac)}"/><sheets>
          <sheet name="Cover" r:id="b"/><sheet name="Charges" r:id="a"/>
          </sheets></workbook>''',
        'xl/_rels/workbook.xml.rels': '''<Relationships>
          <Relationship Id="a" Target="worksheets/sheet1.xml"/>
          <Relationship Id="b" Target="/xl/worksheets/sheet2.xml"/>
          </Relationships>''',
        'xl/styles.xml': '''<styleSheet><numFmts><numFmt numFmtId="165" formatCode="yyyy-mm-dd"/></numFmts>
          <cellXfs><xf/><xf numFmtId="165"/><xf numFmtId="14"/></cellXfs></styleSheet>''',
        'xl/sharedStrings.xml': strings or '<sst><si><r><t>Co</t></r><r><t>st</t></r></si></sst>',
        'xl/worksheets/sheet1.xml': f'<worksheet><sheetData>{sheet}</sheetData></worksheet>',
        'xl/worksheets/sheet2.xml': '''<worksheet><sheetData><row>
          <c t="inlineStr"><is><t>Cover</t></is></c></row></sheetData></worksheet>''',
    }
    output = BytesIO()
    with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
        for name, content in {**parts, **(extra or {})}.items():
            archive.writestr(name, content)
    return output.getvalue()


class WorkbookTables(unittest.TestCase):
    def test_sheet_order_blank_lines_dates_styles_and_strings(self):
        data = workbook('''<row/><row r="4"><c r="C4" t="s"><v>0</v></c></row>
          <row r="6"><c s="1"><v>61</v></c><c r="C6"><v>0.123456789012</v></c></row>
          <row r="8"><c s="2"><v>59.5</v></c><c t="b"><v>0</v></c></row>''')
        self.assertEqual(tables.read(data), [
            (1, [(1, ['Cover'])]),
            (2, [(4, ['', '', 'Cost']), (6, ['1900-03-01', '', '0.123456789012']),
                 (8, ['1900-02-28T12:00:00', 'false'])])])
        data = workbook('<row><c s="1"><v>0</v></c></row>', mac=True)
        self.assertEqual(tables.read(data)[1][1], [(1, ['1904-01-01'])])

    def test_reject_cached_formulas_corrupt_rows_and_bad_references(self):
        for bad in ['<row><c><f>private</f><v>1</v></c></row>', '<row/><row r="1"/>',
                    '<row><c r="A1"/><c r="A1"/></row>', '<row><c r="XFD1"/></row>',
                    '<row><c r="C2"/></row>', '<row><c t="s"><v>-1</v></c></row>',
                    '<row><c s="2"><v>60</v></c></row>', '<row><c t="e"/></row>',
                    '<row><c><v>1</v><v>2</v></c></row>', '<row>']:
            with self.subTest(bad=bad), self.assertRaises(tables.Invalid) as caught:
                tables.read(workbook(bad))
            self.assertNotIn('private', str(caught.exception))

    def test_reject_unsafe_secondary_parts(self):
        for bad in [{'xl/vbaProject.bin': 'private'}, {'../private.xml': '<foo/>'},
                    {'xl/VBA.xml': '<Override ContentType="macroEnabled"/>'},
                    {'xl/worksheets/_rels/sheet1.xml.rels':
                     '<Relationship TargetMode="External" Target="private"/>'},
                    {'a.xml': '<!DOCTYPE a [<!ENTITY x "private">]><a>&x;</a>'},
                    {'a.xml': '<!DOCTYPE a><a/>'.encode('utf-16')},
                    {'a.xml': '<a>' * 41 + '</a>' * 41},
                    {'XL/WORKBOOK.xml': '<foo/>'}]:
            with self.subTest(part=list(bad)), self.assertRaises(tables.Invalid) as caught:
                tables.read(workbook('', extra=bad))
            self.assertNotIn('private', str(caught.exception))

    def test_count_repeated_references_towards_expanded_size(self):
        raw = workbook('<row><c t="s"><v>0</v></c></row>' * 8000,
                       strings='<sst><si><t>' + 'x' * 4096 + '</t></si></sst>')
        with self.assertRaises(tables.Invalid):
            tables.read(raw)

    def test_reject_excessive_sizes_before_expanding_archive(self):
        raw = bytearray(workbook(''))
        start = raw.index(b'PK\x01\x02')
        raw[start + 24:start + 28] = (64_000_001).to_bytes(4, 'little')
        with self.assertRaisesRegex(tables.Invalid, 'Split'):
            tables.read(bytes(raw))

    def test_block_untrusted_parts_even_when_no_sheet_references_them(self):
        for name, xml in [('xl/macrosheets/sheet1.xml', '<worksheet/>'),
                          ('xl/externalLinks/data.xml', '<worksheet/>'),
                          ('metadata.xml', '<?xml version="1.0" encoding="utf-7"?><x/>'),
                          ('metadata.xml', '<x>' + ''.join(f'<a{i}/>' for i in range(4100)) + '</x>')]:
            with self.subTest(name=name), self.assertRaises(tables.Invalid):
                tables.read(workbook('', extra={name: xml}))
