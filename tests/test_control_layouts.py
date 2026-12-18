from unittest import TestCase

from benchmark.workbook import workbook
from evidence.ordinary import review


class Controls(TestCase):
    def test_no_implicit_fee_inclusion(self):
        raw = b'Invoice ID,Description,Amount,Currency,Fee (inclusion unknown)\nA,Service,10,USD,2'
        self.assertFalse(review([raw])[0]['ready'])
        result = review([raw.replace(b'Fee (inclusion unknown)',b'Fee included in amount')])[0]
        self.assertEqual(result['total'],'10')
        self.assertTrue(any('already included' in n for n in result['items'][0]['notes']))

    def test_repeated_printed_column(self):
        raw = (b'References,Entries,Amounts,Amounts,Invoice summary\n'
               b'Invoice No.,Details,Line amount,Currency,Invoice total\n'
               b'007,Service,4.44,EUR,5.55\n007,Setup,1.11,EUR,5.55')
        result = review([raw])[0]
        self.assertTrue(result['reconciled'],result)
        self.assertEqual(result['total'],'5.55')
        self.assertFalse(review([raw[:-1]+b'6'])[0]['ready'])
        self.assertEqual(review([raw.replace(b'5.55',b'5.58')])[0]['residual'],'-0.03')
