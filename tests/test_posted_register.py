import unittest
from evidence.ordinary import review

HEADER = 'Invoice,Account,Period,Currency,Service,Team,Quantity,Rate,Amount,Type\n'


def raw(*rows):
    return (HEADER + ''.join('01,A,2026-02,USD,' + line + '\n' for line in rows)).encode()


SERVICE = 'Compute,Lab,3,2,6,Charge'
DUE = 'Amount due,,,,6,Summary'


class RegisterTest(unittest.TestCase):
    def test_printed_payable_and_scope(self):
        bill = raw(SERVICE,DUE)
        view = review([bill])[0]
        self.assertTrue(view['reconciled'], view)
        self.assertIn('No separate subtotal',str(view))
        for altered in (bill.replace(b',6,Summary',b',7,Summary'),
                        bill.replace(b',2,6',b',3,6'),
                        bill.replace(b'USD,Amount',b'CAD,Amount'),
                        bill.replace(b'01,A',b'02,A',1),
                        bill.replace(b',Charge',b',Credit')):
            self.assertFalse(review([altered])[0]['ready'])

    def test_signed_payments_credits_and_taxes(self):
        bill = raw(SERVICE,'Discount,,,,(2),Credit','Tax,,,,1,Tax',
                   'Total current charges,,,,5,Summary','Previous balance,,,,4,Previous balance',
                   'Payment received,,,,-3,Payment',DUE)
        view = review([bill])[0]
        self.assertEqual(view['total'],'5')
        self.assertEqual(view['due'],'6')
        for altered in (bill.replace(b'-3',b'3'), bill.replace(b'(2)',b'2'),
                        bill.replace(b',5,Summary',b',7,Summary')):
            self.assertFalse(review([altered])[0]['ready'])

    def test_contested_charge_remains_included_once(self):
        bill = raw(SERVICE.replace('Compute','"Compute (Disputed, included in total)"'),DUE)
        self.assertTrue(review([bill])[0]['contested'])
        self.assertFalse(review([bill.replace(b'included',b'excluded')])[0]['ready'])

    def test_incomplete_line_ids_and_controls(self):
        duplicate = raw(SERVICE+',01', SERVICE+',', 'Amount due,,,,12,Summary,')
        duplicate = duplicate.replace(b',Type\n', b',Type,Line ID\n')
        self.assertFalse(review([duplicate])[0]['ready'])
        for name in ('Receipt', 'Receipt ID', 'Net amount'):
            self.assertFalse(review([raw(name+',,,,6,Tax', DUE)])[0]['ready'])

    def test_numeric_payment_retains_decimal_point(self):
        import json
        rows = [dict(invoice='A', account='B', period='2026-02', currency='USD',
                     service=name, team=team, amount=value)
                for name, team, value in [('Hosting','Lab','1001,50'), ('Subtotal','','1001,50'),
                    ('Previous balance','','0'), ('Payment received','','NEG'), ('Amount due','','1,50')]]
        bill = json.dumps(rows).replace('"NEG"', '-1.000').encode()
        self.assertFalse(review([bill])[0]['ready'])
        self.assertEqual(review([bill.replace(b'"1,50"', b'"1000,50"')])[0]['due'], '1000.5')

    def test_printed_only_is_explicit(self):
        view = review([b'Description,Amount,Currency,Date\nHosting,5,USD,2026-03-01\nAmount due,5,USD,2026-03-01\n'])[0]
        self.assertNotIn('due', view)
        self.assertEqual(view['due_authority'], 'printed only')
        self.assertIn('unverified', view['bridge'][-1]['label'])
