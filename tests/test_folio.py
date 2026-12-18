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

    def test_identity_and_extra_money(self):
        for extra in (b'Invoice #,001\n', b'Currency,GBP\n', b'Late fee,3.50\n',
                      b'Account ID,0003\n', b'Customer,Subsidiary\n', b'Amount due,12.30\n'):
            with self.subTest(extra=extra):
                self.assertFalse(ordinary.review([BILL + extra])[0]['ready'])
        self.assertTrue(ordinary.review([BILL + b'PO,other\n'])[0]['ready'])

    def test_decimal_zero_never_picks_a_scale(self):
        raw = b"""Invoice number,0001
Currency,HKD
Description,Qty,Rate,Amount
Compute,1,9.000,9.000
Subtotal,9.000
Previous balance,0.000
Payments received,0.000
Amount due,9.000
"""
        self.assertFalse(ordinary.review([raw])[0]['ready'])
        for style, answer in [('dot','9'), ('comma','9000')]:
            result = ordinary.review([raw], {'0':{'numbers':style}})[0]
            self.assertEqual(result['due'], answer)

    def test_structured_record_stream(self):
        stream = b"""{"invoice_number":"005", "currency":"USD"}
{"quantity": 2, "description":"private", "unit_price":1.25,"amount":2.50}
{"prior_balance":"0","payments_received":"0","subtotal":"2.50","amount_due":"2.50"}
"""
        view = ordinary.review([stream])[0]
        self.assertTrue(view['ready'], view)
        self.assertIn('Record 3.amount_due', str(view))
        self.assertNotIn('private', str(view))
        for bad in (b'{"unknown":{"cost":500}}', b'{"amount":3,"amount":0}', b'{"invoice_number":"5"}'):
            self.assertFalse(ordinary.review([stream + bad])[0]['ready'])

    def test_basis_and_offsetting_errors(self):
        raw = BILL.replace(b'Quantity,', b'Quantity,Price basis,').replace(
            b'2,2.75', b'2000,1000,2.75').replace(b'1,-1.20', b'1,1,-1.20')
        self.assertTrue(ordinary.review([raw])[0]['ready'])
        broken = raw.replace(b'2.75', b'2.76').replace(b'1,1,-1.20', b'1,1,-1.22')
        self.assertFalse(ordinary.review([broken])[0]['ready'])

    def test_dated_ledger_remains_signed(self):
        data = b"""Issuer,Example
Invoice number,AI.0001
Service period,2024-03-01 to 2024-03-31
Currency,AUD
Line ID,Service date,Description,Quantity,Unit price,Amount
0001,2024-03-07,Input tokens,6,3.00,18.00
0002,2024-03-31,Platform fee,,,6.62
,,Current charges,,,24.62
,,Previous balance,,,150.56
,,Payment received,,,-36.27
,,Amount due,,,138.91
"""
        result = ordinary.review([data])[0]
        self.assertTrue(result['ready'], result)
        self.assertEqual(result['due'], '138.91')

    def test_no_scope_or_role_promotion(self):
        import json
        row = dict(description='Compute', quantity='2', rate='1.25', amount='2.50')
        bill = dict(invoice_number='005', currency='USD', items=[row,row],
                    prior_balance='0', payments_received='0', subtotal='5', amount_due='5')
        for extra in (
                dict(references=[dict(label='Disputed item (included in subtotal)',value='Compute')]),
                dict(items=[dict(row,record_type='summary'),row]),
                dict(summary=dict(items=[row,dict(row,rate='-1.25',amount='-2.50')])),
                dict(items=[dict(row,service_start='2026-01-01',service_end_inclusive='2026-01-31'),row]),
                dict(items=[dict(row,currency='USD'), row])):
            self.assertFalse(ordinary.review([json.dumps(bill | extra).encode()])[0]['ready'])
        self.assertFalse(ordinary.review([b'Page 000001 of 000002\n' + BILL])[0]['ready'])
        self.assertFalse(ordinary.review([b'Page 1 of 2\n' + BILL])[0]['ready'])

    def test_dispute_reference_by_id(self):
        raw = BILL.partition(b'Disputed')[0].replace(b'Description,',b'Line ID,Description,').replace(
            b'Inference,',b'01,Inference,').replace(b'Credit,',b'02,Credit,')
        raw += b'Disputed Line ID,Disputed Amount,Status\n02,-1.20,"Disputed, included in amount due"\n'
        self.assertTrue(ordinary.review([raw])[0]['contested'])
        self.assertFalse(ordinary.review([raw.replace(b'02,-1.20',b'2,-1.20')])[0]['ready'])

    def test_control_columns_are_never_line_items(self):
        bill = (b'Invoice number,Currency,Description,Quantity,Unit price,Amount,Subtotal,Opening balance,Payments,Amount due\n'
                b'101,USD,Compute,2,2.00,4.00,,,,\n101,USD,Storage,3,1.00,3.00,7.00,2.00,1.00,8.00\n')
        view = ordinary.review([bill])[0]
        self.assertEqual((view['total'],view['due']), ('7','8'))
        for bad in (bill.replace(b',,,,', b',7,2,1,8'), bill.replace(b'101,USD,Storage',b'102,USD,Storage')):
            self.assertFalse(ordinary.review([bad])[0]['ready'])

    def test_summary_cannot_restate_a_pair(self):
        pair = b'Description,Qty,Rate,Amount\nUsage,1,5,5\nCredit,1,-5,-5\n'
        raw = BILL.replace(b'Subtotal,', b'Account Summary\n' + pair + b'Subtotal,')
        self.assertFalse(ordinary.review([raw])[0]['ready'])

    def test_item_descriptions_cannot_reclassify_controls(self):
        for label in (b'Subtotal', b'Payment received', b'Disputed item (included in subtotal)', b'Total'):
            with self.subTest(label=label):
                self.assertFalse(ordinary.review([BILL.replace(b'Inference',label)])[0]['ready'])

    def test_invoice_total_after_adjustments(self):
        raw = BILL.replace(b'Prior balance', b'Tax,1.00\nPromotional credit,-0.50\nInvoice total,4.80\nPrior balance').replace(b'12.30', b'12.80')
        view = ordinary.review([raw])[0]
        self.assertEqual((view['total'],view['due']), ('4.8','12.8'))
        self.assertFalse(ordinary.review([raw.replace(b'Tax,1.00', b'Tax,0.95')])[0]['ready'])
        for desc in (b'Usage total', 'Storage – total'.encode(), 'Credit total'.encode(), b'Balance Summary', b'Total credits', 'Amount due'.encode(), 'Ａｍｏｕｎｔ ｄｕｅ'.encode()):
            self.assertFalse(ordinary.review([BILL.replace(b'Inference', desc)])[0]['ready'])
