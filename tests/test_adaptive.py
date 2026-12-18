"""Counterfactual pairs for printed controls and invoice-only balances."""
import unittest

from evidence.ordinary import review

BILL = b"""Invoice number,07
Currency,USD
Description,Quantity,Unit price,Amount
Training,2,4.50,9.00
Subtotal,9.00
Tax,0.30
Discount,1.00
Shipping,0.20
Invoice total,8.50
Opening balance,2.00
Payments,1.50
Amount due,9.00
"""


def read(raw, **kw):
    return review([raw], **kw)[0]


class SettlementTest(unittest.TestCase):
    def test_adjustments(self):
        view = read(BILL)
        self.assertTrue(view['ready'], view)
        self.assertEqual((view['total'], view['due']), ('8.5', '9'))
        for key in ('Tax', 'Discount', 'Shipping'):
            self.assertIn(key, str(view['items'][0]['notes']))
        for changed in (BILL.replace(b'0.30', b'0.31'), BILL.replace(b'1.00', b'-1.00'),
                        BILL.replace(b'0.20', b'-0.20'), BILL+b'Shipping,0\n',
                        BILL.replace(b'Invoice total,8.50\n', b'')):
            self.assertFalse(read(changed)['ready'])

    def test_invoice_only_is_not_a_statement_of_payments(self):
        raw = BILL.split(b'Opening')[0] + b'Amount due,8.50\n'
        view = read(raw)
        self.assertTrue(view['ready'], view)
        self.assertEqual(view['due'], '8.5')
        self.assertEqual(len(view['bridge']), 2)
        self.assertFalse(read(raw.replace(b'due,8.50', b'due,8.51'))['ready'])

    def test_partial_is_local_and_not_machine_spend(self):
        for missing in (b'Opening balance,2.00\n', b'Payments,1.50\n', b'Amount due,9.00\n'):
            raw = BILL.replace(missing, b'')
            view = read(raw)
            self.assertFalse(view['ready'])
            self.assertFalse({'total','due','partial','reconciled'} & view.keys())
            self.assertIn('8.50', view['detail'])
            self.assertNotIn('8.50', read(raw.replace(b'4.50', b'5.50'))['detail'])
            self.assertNotIn('8.50', read(raw, workspace_scope='test')['detail'])

    def test_amount_only_has_no_implied_rate(self):
        raw = BILL.replace(b',Quantity,Unit price', b'').replace(b',2,4.50', b'')
        view = read(raw)
        self.assertTrue(view['ready'], view)
        self.assertIn('unit prices', view['detail'])
        self.assertFalse(read(BILL.replace(b',Quantity', b'').replace(b',2,4', b',4'))['ready'])

    def test_sheet_tail_policy_never_applies_to_text_or_json(self):
        from evidence.settlement import _amount, _number, Invalid
        from evidence.tables import Numeric, SheetNumber
        value = '77.31999999999999'
        for style in ('dot','comma'):
            self.assertEqual(_amount(SheetNumber(value), style), 77320000000000)
            for raw in (value, Numeric(value), SheetNumber('77.31999999999997')):
                with self.assertRaises(Invalid):
                    _amount(raw, style)
            with self.assertRaises(Invalid):
                _number(SheetNumber(value), style)
            self.assertEqual(_amount(SheetNumber('77.319999999999'), style), 77319999999999)

    def test_numeric_equivalents_need_different_line_ids(self):
        raw = BILL.replace(b'Training,2,4.50,9.00',
                           b'Training,1,4.50,4.50\nTraining,1,4.5,4.50')
        self.assertFalse(read(raw)['ready'])
        distinct = raw.replace(b'Description', b'Line ID,Description').replace(
            b'Training,1,4.50', b'1,Training,1,4.50').replace(b'\nTraining,', b'\n2,Training,')
        self.assertTrue(read(distinct)['ready'])
        self.assertFalse(read(distinct.replace(b'2,Training', b'1,Training'))['ready'])

    def test_amount_only_sections_cannot_consume_scope_as_spend(self):
        raw = b'Invoice,A\nCurrency,USD\nName,Amount\nGears,10\nWorkspace,5\nSubtotal,15\nAmount due,15\n'
        for label in (b'Workspace', b'Tenant', b'Account', b'Invoice ID', b'Currency',
                      b'Credit', b'Refund', b'Discount', b'Cancelled'):
            self.assertFalse(read(raw.replace(b'Workspace',label), workspace_scope='other')['ready'])

    def test_no_multiplication_of_worksheet_noise(self):
        from decimal import Decimal
        from benchmark.workbook import workbook
        rows = [['Invoice', 'A'], ['Currency','USD'], ['Name','Qty','Rate','Amount'],
                ['Gear',1000000000000,Decimal('100.0000000000001'),100000000000000],
                ['Subtotal',100000000000000],['Amount due',100000000000000]]
        self.assertFalse(read(workbook({'Bill':rows}))['ready'])

    def test_currency_markers_are_checks(self):
        marked = BILL.replace(b'4.50', b'USD 4.50').replace(b'9.00', b'USD 9.00')
        self.assertTrue(read(marked)['ready'])
        self.assertEqual(read(marked.replace(b'USD 4.50', b'EUR 4.50'))['conflict'], 'currency')
        self.assertFalse(read(marked.replace(b'Training', b'Paid in full'))['ready'])

    def test_unsafe_qualifiers_and_reversed_columns(self):
        for words in (b'Do not pay',b'Amounts in hundreds',b'Test',b'Paid',b'Pending'):
            self.assertFalse(read(words+b' invoice\n'+BILL)['ready'])
        for text in (b'Workspace', b'Tenant', b'Service refund', b'Credit for outage',
                     b'Amount paid to date', b'Discount applied', b'Waived charge'):
            raw = (b'Invoice,A\nCurrency,USD\nAmount,Name\n10,Gears\n5,' + text +
                   b'\nSubtotal,15\nAmount due,15\n')
            self.assertFalse(read(raw, workspace_scope='other')['ready'], text)

    def test_separate_envelopes_do_not_create_a_bill(self):
        raw = (b'[{"invoiceId":"one","currency":"USD","items":[{"name":"Gear","amount":5}]},'
               b'{"invoice":{"subtotal":5,"amountDue":5}}]')
        self.assertFalse(read(raw)['ready'])

    def test_invalid_encoding_is_held(self):
        self.assertFalse(read(b'{"invoice":"\x81"}')['ready'])

    def test_single_item_collection_in_a_record_stream(self):
        raw = (b'{"invoiceId":"one","currency":"USD"}\n'
               b'{"items":[{"name":"Gear","amount":5}]}\n'
               b'{"subtotal":5,"amountDue":5}')
        self.assertEqual(read(raw)['due'], '5')
        self.assertFalse(read(raw.replace(b'"items":', b'"invoiceId":"two","items":'))['ready'])

    def test_itemized_adjustments_and_status(self):
        for text in (b'Credit reversal', b'Sales tax'):
            self.assertTrue(read(BILL.replace(b'Training', text))['ready'])
        for text in (b'Estimated cost', b'Pro forma charge', b'Service refund'):
            self.assertFalse(read(BILL.replace(b'Training', text))['ready'])
