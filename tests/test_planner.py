import json
import unittest
from argparse import Namespace
from dataclasses import replace
from datetime import date
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from dashboard import history, load
from forecast import DAY, EXAMPLES, Plan, forecast_json
from planner import Workspace, changes, deadline, safe_target, teams_by_day


DEMO = Namespace(demo=True, api=False)
START = date(2025, 4, 1)


def custom(values, days, allowance=10, price='0.125', window=1):
    cutoff = START + len(values)*DAY
    plan = Plan(START, cutoff+(days-1)*DAY, F(allowance), F(price), window)
    return Workspace(plan, cutoff, list(map(F, values)), 'Test')


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.demo = load(DEMO)

    def test_april(self):
        m = self.demo.evaluate({})
        self.assertEqual(m['cutoff'], date(2025, 4, 15))
        self.assertEqual((m['used'], m['allowance'], m['days']), ('5,600', '12,000', 16))
        change = m['change']
        self.assertEqual((change['previous'], change['recent'], change['percent']), ('280', '520', '85.7'))
        self.assertEqual((m['pace'], m['baseline'], m['projected']), ('520', '13,920', '115.20'))
        self.assertEqual(m['crossing'], date(2025, 4, 27))
        self.assertEqual((m['safe'], m['reduction'], m['percent']), ('400', '120', '23.1'))
        self.assertEqual((m['finish'], m['planned'], m['first']), ('12,000', '0.00', None))
        self.assertEqual(m['deadline'], date(2025, 4, 19))
        self.assertEqual(m['points'][13]['exact'], '5600')
        self.assertEqual(m['points'][14]['exactPlan'], '6000')
        self.assertEqual(m['points'][14]['exact'], '6120')
        self.assertEqual(len(m['points']), 30)

    def test_cost_of_waiting_and_first_crossing(self):
        for wait, total, cost, safe in [(4, '12,000', '0.00', '360'),
                                        (5, '12,160', '9.60', '345.45'),
                                        (7, '12,480', '28.80', '306.66')]:
            m = self.demo.evaluate(dict(wait=wait, target='360'))
            self.assertEqual((m['finish'], m['planned'], m['safe']), (total, cost, safe))
            self.assertEqual(m['feasible'], wait == 4)
            self.assertEqual(m['minimumCost'], cost)
            self.assertEqual(m['waits'][-1]['delta'], '28.80')
        self.assertEqual(m['first'], date(2025, 4, 29))
        self.assertEqual(m['shortfall'], '480')

    def test_cli_parity(self):
        for w in [self.demo, custom([0, '1.25', 3], 5, window=3)]:
            report = json.loads(forecast_json(w.plan, w.values, w.cutoff, w.label)[0])
            for i, case in enumerate(report['scenarios']):
                m = w.evaluate(dict(scenario=i))
                self.assertEqual(m['signal'], report['signal'])
                for field, key in [('baseline', 'projected_cycle_end_credits'),
                                   ('projected', 'estimated_total_overage_usd'),
                                   ('pace', 'credits_per_day')]:
                    self.assertEqual(float(m[field].replace(',', '')), case[key])
                self.assertEqual(str(m['crossing']), str(case['first_projected_overage_date']))
        avg = self.demo.evaluate({'scenario': 0})
        self.assertEqual((avg['status'], avg['baseline'], avg['crossing']), ('within', '12,000', None))
        self.assertEqual(avg['signal'], 'PROJECTED OVERAGE')

    def test_exhaustive_deadline(self):
        for left, d, rate, minimum in product(range(-1, 24), range(7), range(8), range(8)):
            balance, pace, floor = F(left, 3), F(rate, 3), F(minimum, 3)
            possible = [k for k in range(d) if k*pace+(d-k)*floor <= balance]
            expected = max(possible) if possible and d*pace > balance else None
            self.assertEqual(deadline(balance, d, pace, floor), expected)

    def test_boundary_cases(self):
        self.assertEqual(safe_target(F('1.0199999'), 1), F('1.01'))
        self.assertIsNone(safe_target(F(-1), 2))
        self.assertIsNone(safe_target(F(1), 0))
        w = custom([5], 2)
        self.assertIsNone(w.change)
        self.assertEqual(w.evaluate({})['status'], 'unknown')
        self.assertEqual(w.evaluate({'floor': '6'})['status'], 'impossible')
        self.assertEqual(w.evaluate({'floor': '2.5'})['offset'], 0)
        self.assertEqual(w.evaluate({'floor': '0'})['offset'], 1)
        self.assertEqual(w.evaluate({'target': '7'})['more'], True)
        self.assertEqual(custom([0], 1).evaluate({})['status'], 'within')
        self.assertEqual(custom([10], 1).evaluate({'floor': '0'})['safe'], '0')
        self.assertEqual(custom([11], 1).evaluate({})['incurred'], '0.12')
        self.assertEqual(custom([11], 1).evaluate({})['status'], 'over')
        free = custom([5], 2, price=0).evaluate({})
        self.assertEqual((free['projected'], free['crossing']), ('0.00', START+2*DAY))
        closed = custom([2, 9], 0)
        self.assertEqual(closed.evaluate({})['status'], 'closed')
        self.assertIsNone(closed.evaluate({})['snapshot'])
        self.assertEqual(history(closed)['total'], '11.00')
        self.assertIsNone(history(w))
        self.assertEqual(history(self.demo)['count'], 23)

    def test_contract_and_rounding(self):
        m = custom([0, 0, 1], 4, price='0.000013', window=3).evaluate(dict(wait=1))
        self.assertEqual(m['points'][3]['exactPlan'], '4/3')
        self.assertEqual(m['safe'], '2.88')
        self.assertEqual(m['price'], '0.000013')
        self.assertIsNone(custom([0, 1], 1).change['percent'])

    def test_bad_inputs(self):
        for settings in [None, dict(target='1'), dict(target='NaN'), dict(floor='-3'),
                         dict(wait=-1), dict(wait=16), dict(floor=1), dict(target='1e80000'),
                         dict(scenario=True), dict(scenario=-1), dict(target='400.111')]:
            with self.assertRaises(ValueError):
                self.demo.evaluate(settings)

    def test_snapshot_drift_revision_and_changed_terms(self):
        saved = json.loads(json.dumps(self.demo.evaluate({})['snapshot']))
        later = load(DEMO, True)
        result = later.compare(saved)
        self.assertEqual(result['drift'], '150')
        self.assertEqual(result['safe'], '383.33')
        self.assertEqual(result['finish'], '12,150')
        self.assertEqual(result['cost'], '9.00')
        self.assertEqual(result['baselineCost'], '115.20')
        self.assertEqual(self.demo.compare(saved)['rows'], [])
        for field in ['path', 'baseline', 'terms', 'cutoff', 'history', 'settings']:
            with self.assertRaises(ValueError):
                later.compare({**saved, field: None})
        with self.assertRaisesRegex(ValueError, 'Different'):
            replace(later, plan=replace(later.plan, price=F(1))).compare(saved)
        with self.assertRaisesRegex(ValueError, 'Historical'):
            replace(later, values=[F(1)]+later.values[1:]).compare(saved)
        with self.assertRaisesRegex(ValueError, 'later'):
            self.demo.compare(later.evaluate({})['snapshot'])

    def test_attribution(self):
        change = self.demo.change
        self.assertEqual(change['teams'][0][0], 'Engineering')
        self.assertEqual(sum(F(row[3]) for row in change['teams']), 240)
        self.assertEqual(change['teams'][2][-1], '-20')
        self.assertEqual(change['teams'][3], ['Unallocated', '10', '20', '10'])
        self.assertNotIn('teams', changes(self.demo.plan, self.demo.values, None))
        with TemporaryDirectory() as temp:
            path = Path(temp)/'teams.csv'
            for row in ['A,251', 'A,1\n2025-04-01,A,2', 'Unallocated,0', 'A,-3', ',9', 'A,1,2']:
                path.write_text('date,team,credits\n2025-04-01,'+row)
                with self.assertRaises(ValueError):
                    teams_by_day(path, self.demo.plan, self.demo.values)

    def test_csv_replay_and_missing_day(self):
        args = Namespace(demo=False, csv=EXAMPLES/'daily-credits.csv', plan=EXAMPLES/'plan.json',
                         api=False, as_of=date(2025, 4, 15), teams=None)
        self.assertEqual(load(args).evaluate({})['floor'], '')
        args.as_of += 2*DAY
        with self.assertRaisesRegex(ValueError, 'Missing credits'):
            load(args)

    @patch('forecast.workspace_days')
    def test_api_path_uses_shared_adapter(self, days):
        days.return_value = [(START, '0.09')]
        args = Namespace(demo=False, api=True, plan=EXAMPLES/'plan.json', as_of=START+DAY, teams=None)
        self.assertEqual(load(args).values, [F('0.09')])
        days.assert_called_once_with(START, START+DAY)
