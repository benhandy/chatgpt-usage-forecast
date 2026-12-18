from unittest import TestCase

from evidence.ordinary import review


class StatementEvidence(TestCase):
    def test_printed_and_calculated_amounts_are_distinct(self):
        table = b'Type,Amount,Currency\nService,9,USD\nTotal,9.01,USD'
        r = review([table])[0]
        self.assertFalse(r['reconciled'])
        item = r['discrepancies'][0]
        self.assertEqual((item['amount'],item['calculated'],item['relation'],item['difference']),
                         ('$9.01','$9','below','$0.01'))

    def test_credit_advice_net_amount_excludes_reference_price(self):
        table = (b'Invoice ID,Original invoice ID,Line ID,Type,List price,Net amount,Currency\n'
                 b'B,A,001,Credit,(120),(110),EUR')
        r = review([table])[0]
        self.assertEqual(r['total'], '-110')
        self.assertFalse(r['reconciled'])
        self.assertFalse(review([table.replace(b'B,A,',b'B,B,')])[0]['ready'])
