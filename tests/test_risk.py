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


class Paths(unittest.TestCase):
    def test_original_path_parity(self):
        from risk.study import company_year
        from lab.experiment import business

        actual = company_year(1, 4)
        for a,b in zip(actual, business(1,4)):
            for k in ('None','Threshold','Confirmation','Incumbent'):
                row, path = a['policies'][k], b['paths'][k]
                self.assertEqual((row['cost'],row['day']), (path['cost'],path.get('day')))
            if b['paths']['Incumbent']['day']:
                self.assertEqual(a['policies']['Incumbent']['regret'],b['regret'])

    def test_scored_fit_includes_equality_and_excludes_holds(self):
        from risk.study import summarize, company_year
        rows = company_year(3,0)
        for i, row in enumerate(rows):
            row['policies']['Incumbent'].update(day=None if i else 7,
                projected=row['target'],exposure=1)
        baseline = summarize(rows, 'Incumbent')
        self.assertEqual((baseline['fits'],baseline['misses'],baseline['missExposure']), (1,1,1))
        self.assertEqual(summarize(rows,'None')['fixedN'],1)


class Registration(unittest.TestCase):
    def test_holdout_is_disjoint(self):
        from risk.report import SEEDS
        from lab.protocol import HELD_OUT, DEVELOPMENT, DEMO
        self.assertEqual(len(set(SEEDS)),20)
        self.assertFalse(set(SEEDS).intersection((*HELD_OUT,*DEVELOPMENT, DEMO)))

    def test_coverage_gate_prevents_silence(self):
        from risk.report import gates
        p = dict(fixedExposure=100, exposure=100, p95Exposure=10,
                 fits=100, missExposure=100, harmful=0, uncovered=0, cost=100,
                 quality=95, lost=0, outcomes=1000)
        candidate = dict(p, fixedExposure=90, exposure=90, missExposure=0, fits=1)
        self.assertFalse(all(gates(p, candidate).values()))
        candidate.update(fits=100)
        self.assertTrue(all(gates(p, candidate).values()))

    def test_development_only_diagnostic(self):
        from risk.report import original
        from risk.study import company_year, summarize
        old = original([3])
        now = summarize([r for i in range(6) for r in company_year(3,i)],'Incumbent')
        self.assertEqual(old,{k: now[k] for k in old})
