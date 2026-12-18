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

