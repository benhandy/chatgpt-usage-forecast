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
