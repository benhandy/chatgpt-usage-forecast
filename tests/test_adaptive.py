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
