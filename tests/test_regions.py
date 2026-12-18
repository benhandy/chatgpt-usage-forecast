import unittest

from evidence import regions, tables


HEADER = b'Issuer,Vendor\nCustomer,Buyer\nInvoice number,001\nCurrency,USD\n'
HEADINGS = b'Description,Qty,Unit price,Line amount\n'
ITEM = b'"Inference, shared",2,3,6\n'
TOTALS = b'Prior balance,0\nPayments received,0\nSubtotal,12\nAmount due,12\n'


def sheets(*parts):
    return [(i, tables.read(part)[0][1]) for i, part in enumerate(parts, 1)]


class RegionsTest(unittest.TestCase):
    def test_flat_export(self):
        self.assertIsNone(regions.extract(sheets(HEADINGS + ITEM)))

    def test_blank_and_page_boundaries(self):
        raw = HEADER + b'Page 1 of 2\n' + HEADINGS + ITEM + b'\nPage 2 of 2\n' + HEADINGS + ITEM + TOTALS
        doc = regions.extract(sheets(raw))
        self.assertEqual(len(doc.lines), 2)
        self.assertEqual(doc.lines[1]['description'],
                         ('Inference, shared', 'Sheet 1 · row 11 · column A'))
        self.assertEqual(doc.fields[2][1], '001')

    def test_vertical(self):
        matrix = b'Line,1,2\nDescription,A,B\nQuantity,2,2\nUnit price,3,3\nAmount,6,6\n'
        for order in [(HEADER, matrix, TOTALS), (TOTALS, matrix, HEADER)]:
            doc = regions.extract(sheets(*order))
            self.assertEqual(doc.lines[1]['amount'], ('6', 'Sheet 2 · row 5 · column C'))

    def test_split_headings_and_wide_summary(self):
        raw = (HEADER + b'Description,Qty,Unit,Line\n,,price,amount\n' + ITEM +
               b'Subtotal,Amount due\n6,6\nDisputed item (included in subtotal),A,6\n')
        doc = regions.extract(sheets(raw))
        self.assertEqual(doc.lines[0]['rate'][0], '3')
        self.assertEqual(doc.fields[-1][0:2], ('payable', '6'))
        self.assertEqual(doc.disputes, [('A', '6', 'Sheet 1 · row 10 · column C')])

    def test_unexplained_regions(self):
        for extra in (b'Late fee,3\n', HEADER, TOTALS, HEADINGS + ITEM, b'Cost,400\n'):
            with self.subTest(extra=extra), self.assertRaises(tables.Invalid):
                regions.extract(sheets(HEADER, HEADINGS + ITEM, TOTALS, extra))
        for tail in (b'\nUnknown,2\n', HEADINGS, b'\nA,2,2,4,5\n'):
            with self.subTest(tail=tail), self.assertRaises(tables.Invalid):
                regions.extract(sheets(HEADER + HEADINGS + ITEM + TOTALS + tail))
