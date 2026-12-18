"""Fictional values-only workbooks. Styles are evidence, never display text."""
from unittest import TestCase
from xml.sax.saxutils import quoteattr

from evidence import tables
from test_tables import workbook


def sheet(code=None, *, field=165, row='<row><c s="1"><v>1650</v></c></row>'):
    custom = '' if code is None else (
        f'<numFmts><numFmt numFmtId="{field}" formatCode={quoteattr(code)}/></numFmts>')
    styles = (f'<styleSheet>{custom}<cellXfs><xf/>'
              f'<xf numFmtId="{field}"/></cellXfs></styleSheet>')
    return workbook(row, extra={'xl/styles.xml': styles})


class NumericStyles(TestCase):
    def test_ordinary_decimals_and_date_serials(self):
        for code in ('0', 'General', '#,##0', '#,##0.00', '#,##0.00_);[Red](#,##0.00)', '0.00;-0.00;0;@'):
            result = tables.read(sheet(code))[1][1][0][1][0]
            self.assertIsInstance(result, tables.Numeric)
            self.assertEqual(result, '1650')
        for code in ('yyyy-mm-dd', 'm/d/yy hh:mm', '[$-409]d-mmm-yy;@', 'yyyy-mm-dd"T"hh:mm:ss.000'):
            row = '<row><c s="1"><v>61</v></c></row>'
            self.assertEqual(tables.read(sheet(code, row=row))[1][1], [(1, ['1900-03-01'])])

    def test_reject_ambiguous_numeric_formats_without_echo(self):
        for code in ('0%', '0 "cents"', '"EUR "0.00', '0 "micros"', '0 "list price"',
                     '0.0,,', '#,###,', '[$USD-409]0', '0 "private"', '0;0', '0;-0 "cents"',
                     '0;-0;;@', r'0\%', '0.00;[Red](0.00)%', 'yyyymmdd "cents"'):
            with self.subTest(code=code), self.assertRaises(tables.Invalid) as caught:
                tables.read(sheet(code))
            self.assertEqual(str(caught.exception), tables.NUMBER_STYLE)
        for field in (5, 7, 9, 10, 44, 165):
            with self.subTest(field=field), self.assertRaises(tables.Invalid):
                tables.read(sheet(field=field))

    def test_default_style_inheritance_and_unused_formats(self):
        row = '<row><c><v>10</v></c><c s="1" t="inlineStr"><is><t>Text</t></is></c></row>'
        self.assertEqual(tables.read(sheet('0%', row=row))[1][1], [(1, ['10', 'Text'])])
        with self.assertRaises(tables.Invalid):
            tables.read(sheet('0%', row=row.replace('<row>', '<row s="1" customFormat="1">')))
        columns = ('<worksheet><cols><col min="1" max="1" style="1"/></cols><sheetData>'
                   + row + '</sheetData></worksheet>')
        styles = '<styleSheet><cellXfs><xf/><xf numFmtId="9"/></cellXfs></styleSheet>'
        with self.assertRaises(tables.Invalid):
            tables.read(workbook('', extra={'xl/styles.xml': styles, 'xl/worksheets/sheet1.xml': columns}))
        base = ('<styleSheet><cellStyleXfs><xf numFmtId="10"/></cellStyleXfs>'
                '<cellXfs><xf xfId="0"/></cellXfs></styleSheet>')
        with self.assertRaises(tables.Invalid):
            tables.read(workbook(row, extra={'xl/styles.xml': base}))
