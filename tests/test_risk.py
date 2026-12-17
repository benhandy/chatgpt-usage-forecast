"""Use development seeds only. No test selects a fresh cohort by results."""
from copy import deepcopy
from dataclasses import replace
import unittest

from lab.evidence import snapshot
from lab.policy import recommend
from lab.world import history
from risk import assess
from risk.policy import buffer, stress


class RiskDecisions(unittest.TestCase):
    def setUp(self):
        self.world = history(3, 0, 1, [])
        self.view = snapshot(self.world, 8)

    def test_as_of(self):
        before = assess(self.view)
        w = deepcopy(self.world)
        for record in w['stream']:
            if record['recorded'] > 8:
                record['batch'] = 999999
        w['events'] = [{'kind': 'Retries'}]
        w['truth'] = [None]*len(w['truth'])
        self.assertEqual(before, assess(snapshot(w, 8)))
        self.assertEqual('unsupported', assess(snapshot(w, 6))['status'])

    def test_projection_parity_and_shadow_cost(self):
        menu = recommend(self.view)
        for row in menu['choices']:
            values = stress(self.view, row)
            self.assertEqual(values['Central'], row['cost'])
            self.assertGreaterEqual(values['Retries'], row['cost'])
            self.assertGreaterEqual(values['Price'], row['cost'])
            if 'Swift' in row['actions']:
                self.assertGreater(values['Quality pause'], row['cost'])

    def test_included_usage_is_not_cash(self):
        self.view['contract'] = replace(self.world['terms'], pool=1000000000, fixed=320000)
        self.assertEqual('hold', assess(self.view)['pick'])
        self.view['contract'] = replace(self.view['contract'], budget=1)
        r = assess(self.view)
        self.assertEqual(('infeasible', 319999), (r['status'],r['minimumResidual']))

    def test_buffer_and_last_day(self):
        self.assertIsNone(buffer(recommend(snapshot(self.world, 6)),100))
        v = snapshot(self.world,30)
        v['controls']['approval'] = 0
        for row in recommend(v)['choices']:
            self.assertEqual(stress(v,row)['Delay'],recommend(v)['forecast'])

    def test_flat_tally(self):
        v = self.view
        for d in v['days']:
            d.update(batch=10, batchRate=8, retries=2, protected=2, rate=100, overlap=0, duplicate=0)
        values = stress(v, recommend(v)['choices'][0])
        # 8 days at 100 plus 23 days with only future usage perturbed.
        self.assertEqual(values['Central'],3100)
        self.assertEqual(values['Retries'],3330)
        self.assertEqual(values['Price'],3445)
