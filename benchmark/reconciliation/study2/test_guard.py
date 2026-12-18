"""Checks on disposable data. No implementation is imported."""
from copy import deepcopy
import unittest

import crosscheck
import ledger
import readback


class Integrity(unittest.TestCase):
    def test_all_classes(self):
        for c in ledger.cases('control'):
            crosscheck.account(c)

    def test_financial_drift(self):
        for n in range(25):
            c = ledger.make_case('control', n%24, n)
            c['truth']['current'] = '0'
            with self.assertRaises(ValueError):
                crosscheck.account(c)

    def test_nonamount_evidence(self):
        for n in (13, 17, 18, 21, 22):
            c = ledger.make_case('control', 20, n)
            c['truth']['evidence'] = 'dispute' if n < 20 else 'unanswerable' if n == 21 else 'incompatible'
            with self.assertRaises((ValueError, TypeError)):
                crosscheck.account(c)

    def test_body_and_source(self):
        import render
        for n in (0, 4, 12, 17, 18, 24):
            c = ledger.make_case('control', 1, n)
            _, blob, meta = render.describe({k:c[k] for k in ('id','design','index','data')})
            c['trace'] = meta['trace']
            readback.audit(c,blob,meta['files'][0]['format'])
            for defect in ('row','value','trace'):
                altered = deepcopy(c)
                if defect == 'row':
                    altered['trace'][0]['row'] += 1
                elif defect == 'trace':
                    altered['trace'].pop()
                else:
                    altered['data']['tables'][0]['rows'][0]['amount'] = '0'
                with self.assertRaises(ValueError):
                    readback.audit(altered,blob,meta['files'][0]['format'])


if __name__ == '__main__':
    unittest.main()
