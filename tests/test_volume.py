"""Differential checks against the unfactored financial pipeline."""
import random
from unittest import TestCase
from unittest.mock import patch

from evidence import ordinary


def invoice(size=1060, seed=1):
    rng = random.Random(seed)
    data = ['Service date,Line ID,Provider,Account,Project,Type,Cost,Currency']
    for i in range(size):
        n = rng.choice(['12.25','2','0.04','-0.12'])
        kind = rng.choice(['Service','Charge','Subscription'])
        data.append(f'2026-08-{i%3+1:02},L{i},A,B,P{i%4},{kind},{n},USD')
    return data


class LargeLedger(TestCase):
    def compare(self, data):
        payload = '\n'.join(data).encode()
        with patch.object(ordinary, '_multiplicities', lambda rows, *_: (rows, None)):
            expected = ordinary.review([payload])
        got = ordinary.review([payload])
        self.assertEqual(expected, got)
        return got[0]

    def test_factored_and_unfactored_bill_have_identical_evidence(self):
        for seed in range(5):
            with self.subTest(seed=seed), patch.object(ordinary,'_records',wraps=ordinary._records) as records:
                result = self.compare(invoice(seed=seed))
                self.assertTrue(result['ready'])
                self.assertLess(len(records.call_args.args[0]), 200)
                self.assertIn('1,060 lines counted once', str(result))

    def test_final_row_can_invalidate_the_entire_preview(self):
        data = invoice()
        for line in [data[1], data[1].replace('L0','Subtotal'),data[1].replace(',A,',',B,'),
                     '2026-08-01,L9999,A,B,P,Service,1.234,USD',
                     '2026-08-01,L9999,A,B,P,Void,2,USD',
                     '2026-08-01,L9999,A,B,P,Service,2,KWD',
                     '2026-08-01,L9999,A,B,P,Service,=1,USD',
                     ',,,,,Total,2000,USD']:
            with self.subTest(tail=line):
                self.compare(data+[line])

    def test_other_evidence_never_receives_factored_rows(self):
        with patch.object(ordinary,'_multiplicities',side_effect=AssertionError):
            payload = '\n'.join(invoice()).encode()
            ordinary.review([payload,payload])
