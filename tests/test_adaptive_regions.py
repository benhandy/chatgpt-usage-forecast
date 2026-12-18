"""Check invoice structure independently of settlement arithmetic."""
import unittest

from benchmark.workbook import workbook
from evidence import regions, tables
from evidence.ordinary import review


def parse(raw):
    return regions.extract(tables.read(raw))


HEAD = b'Invoice ID,0012\nCurrency,CAD\n'
ITEMS = b'Name,Amount\nDelivery,8\nReturn,-1\n'
CLOSE = b'Net amount,7\nAmount due,7\n'


class AdaptiveRegions(unittest.TestCase):
    def test_control_boundary_and_missing_evidence(self):
        for tail in (CLOSE, b'Net amount,7\n', b'Paid,2\n' + CLOSE,
                     b'Opening balance,1\n' + CLOSE):
            doc = parse(HEAD + ITEMS + tail)
            self.assertEqual([r['amount'][0] for r in doc.lines], ['8', '-1'])
            self.assertEqual(doc.fields[0][:2], ('internal', '0012'))
            self.assertEqual(len(doc.fields), 2 + len(tail.splitlines()))
            self.assertEqual(set(doc.lines[0]), {'description', 'amount'})
        self.assertTrue(review([HEAD + ITEMS + CLOSE])[0]['ready'])
        for tail in (b'Paid,2\n' + CLOSE, b'Opening balance,1\n' + CLOSE, b'Net amount,7\n'):
            self.assertFalse(review([HEAD + ITEMS + tail])[0]['ready'])

    def test_competing_roles_and_controls(self):
        raw = (b'Document no\tISO currency\tDate\n009\tCAD\t2026-01-02\n'
               b'SKU\tService\tHours\tRate\tNet\nQ8\tTraining\t2\t4\t8\n'
               b'Net\t\t\t\t8\nTax\t1\nTotal\t9\nOutstanding\t9\n')
        doc = parse(raw)
        self.assertEqual(doc.lines[0]['asset'][0], 'Q8')
        self.assertEqual(doc.lines[0]['amount'][0], '8')
        self.assertEqual(doc.fields[3], ('subtotal', '8', 'Sheet 1 · row 5 · column E'))
        self.assertEqual(doc.fields[-2][:2], ('billed', '9'))
        self.assertTrue(review([raw])[0]['ready'])
        for bad in (raw.replace(b'Hours', b'Minutes'), raw.replace(b'SKU', b'Name'),
                    raw.replace(b'Total\t9', b'Total\t8'), raw + b'Net total\t8\n'):
            self.assertFalse(review([bad])[0]['ready'])

    def test_caption_authority(self):
        raw = HEAD + ITEMS + CLOSE
        self.assertEqual(parse(b'Lake View Systems\n\n' + raw), parse(b'\n\n' + raw))
        for title in (b'Draft Services', b'Credit Services', b'Amounts in cents',
                      b'Lake View Systems 2', b'Unknown'):
            self.assertFalse(review([title + b'\n' + raw])[0]['ready'])
        self.assertFalse(review([raw + b'Lake View Systems\n'])[0]['ready'])

    def test_no_new_sheet_joins_or_flat_export_capture(self):
        rows = [['Invoice ID', '013'], ['Currency', 'USD'], ['Activity', 'Charge'], ['A', '7']]
        close = [['Subtotal', '7'], ['Total due', '7']]
        self.assertTrue(review([workbook({'Invoice':rows + close})])[0]['ready'])
        self.assertIsNone(parse(workbook({'Detail':rows, 'Totals':close})))
        self.assertIsNone(parse(b'Invoice ID,Description,Amount,Currency\n1,Service,7,CAD\n'))
        self.assertIsNone(parse(HEAD + b'Service date,Name,Amount\n2026-01-01,A,7\n' + CLOSE))

    def test_paired_controls_same_width_as_items(self):
        raw = (b'Blue Ridge\nInvoice\nInvoice number,009,Account number,A7\nCurrency,CAD\n'
               b'Charge Register\nDescription,Quantity,Rate,Amount\nHosting,2,4,8\n'
               b'Subtotal,8,Opening balance,3\nPayments,1,Amount due,10\n')
        self.assertEqual(review([raw])[0]['due'], '10')
        for bad in (b'Pending Payment', b'Draft Bill', b'Amounts In Cents', b'Account B'):
            self.assertFalse(review([raw.replace(b'Blue Ridge', bad)])[0]['ready'])

    def test_item_context_preserves_local_metadata(self):
        for headings, body in (
            (b'Service Date,Work Order,Description,Units,Rate,Amount', b'2026-03-10,Q1,Labor,2,4,8'),
            (b'Department,Charge Description,GL Account,Amount', b'Lab,Tools,6100,8'),
            (b'Item Code,Service,Amount', b'T5,Parts,8'),
            (b'Line No,Extension,Product / Service,PO Reference', b'01,8,Parts,P7'),
        ):
            raw = (HEAD + b'Current Charges\n' + headings + b'\n' + body +
                   b'\nSettlement\nSubtotal,Opening Balance,Payments,Amount due\n8,3,1,10\n')
            with self.subTest(headings=headings):
                self.assertEqual(review([raw])[0]['due'], '10')
                self.assertFalse(review([raw.replace(headings, headings + b',Unknown')])[0]['ready'])
                if b'Service Date' in headings:
                    self.assertFalse(review([raw.replace(b'2026-03-10', b'2026-02-30')])[0]['ready'])
