import unittest

from evidence import ordinary

BILL = b"""Issuer,Vendor
Customer,Buyer
Invoice number,0001
Account number,0002
Currency,USD
Description,Quantity,Unit price,Line amount
Inference,2,2.75,5.50
Credit,1,-1.20,-1.20
Subtotal,4.30
Prior balance,10.00
Less payments,2.00
Amount due,12.30
Disputed item (included in subtotal),Credit,-1.20
"""


class BillTest(unittest.TestCase):
    def test_credit(self):
        result = ordinary.review([BILL])[0]
        self.assertTrue(result['ready'], result)
        self.assertEqual(result['due'], '12.3')
        self.assertIn('−1.20', result['detail'])

    def test_wrong_product_still_balances(self):
        result = ordinary.review([BILL.replace(b'2.75', b'2.76')])[0]
        self.assertFalse(result['ready'])
        self.assertEqual(result['conflict'], 'product')
