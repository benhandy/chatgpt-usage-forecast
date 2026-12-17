import json
import unittest
from decisions.fixtures import fixture, records


class Replay(unittest.TestCase):
    def test_cutoffs_and_observed_only(self):
        for stage, through in enumerate([20, 27, 30, 30]):
            src = fixture(stage=stage)
            self.assertEqual(len(src['days']), 2 * through)
            for day in src['days']:
                self.assertLessEqual(int(day['date'][-2:]), through)
                value = sum(n*r for n, r in zip(day['calls'], day['rates']))
                self.assertEqual(value, 28000 if '-05-' in day['date'] else
                                 48000 if day['date'] <= '2025-06-20' else 25500)
            self.assertEqual(len({r['ref'] for r in records(src)}), 14*through)

from decisions.analysis import summarize, validate


class Economics(unittest.TestCase):
    def test_bridge(self):
        m = summarize(validate(fixture()))
        self.assertEqual((m['spend'], m['unit'], m['oldUnit']), (960000, 1200, 1400))
        self.assertEqual((m['growth'], m['unitChange']), (7143, -1429))
        self.assertEqual((m['volume'], m['efficiency']), (560000, -160000))

    def test_missing_and_empty(self):
        self.assertNotIn('unit', summarize(fixture('Incomplete')))
        src = fixture()
        for d in src['days']:
            d['successes'] = 0
        self.assertNotIn('unit', summarize(src))

    def test_invalid_and_perturbed_records(self):
        src = fixture()
        src['days'][-1]['rates'][0] = 9
        self.assertEqual(summarize(validate(src))['spend'], 962400)
        for x in [True, -1, 0.5, None, '8', 10**50]:
            src['days'][-1]['rates'][0] = x
            with self.assertRaisesRegex(ValueError, 'Row 40'):
                validate(src)

from decisions.quality import run, compare, evaluations


class Quality(unittest.TestCase):
    def test_cheapest_rejected(self):
        good, bad = evaluations('June')
        self.assertFalse(good['reasons'])
        self.assertEqual(len(bad['reasons']), 3)
        self.assertTrue(evaluations('Quality failure')[0]['reasons'])

    def test_incompatible(self):
        base = run('Atlas')
        other = run('Swift')
        other['cases'].pop('T02')
        other['evaluator'] = 'changed'
        result = compare(base, other)
        self.assertEqual((result['missing'], len(result['reasons'])), (1, 2))

from decisions.optimizer import settings, reprice


class Pricing(unittest.TestCase):
    def price(self, actions, **opts):
        s = fixture()
        return reprice(s['days'][-7:], settings(s, 20, opts), actions, {'Swift': 3})

    def test_overlap(self):
        self.assertEqual(self.price(['Swift'])['pace'], 33000)
        self.assertEqual(self.price(['skip'])['pace'], 36000)
        both = self.price(['skip', 'Swift'])
        self.assertEqual((both['pace'], both['routed'], both['skipped']), (24000, 2400, 1500))
        self.assertEqual(both['byId']['retry'], 1000)

    def test_constraints(self):
        self.assertEqual(self.price(['skip', 'Swift'], protect='Triage')['pace'], 40800)
        self.assertEqual(self.price(['skip'], demand=150)['skipped'], 2000)
        for rollout in range(0, 101, 7):
            m = self.price(['skip', 'Swift'], rollout=rollout, demand=103)
            self.assertEqual(sum(m['byId'].values()), m['pace'])

from decisions.optimizer import search, POLICY
from unittest.mock import patch


class Search(unittest.TestCase):
    def solve(self, case='June', **options):
        src = fixture(case)
        return search(src, summarize(src), case, options)

    def test_deadline(self):
        m = self.solve()
        self.assertEqual((m['normal'], m['unchanged'][24], m['crossing']), (1440000, 1200000, 26))
        p = m['best']
        self.assertEqual((p['overlap'], p['cost'], p['delay'], p['latest']), (3000, 1200000, 24000, 21))
        self.assertEqual(self.solve(start=22)['current']['cost'], 1224000)
        self.assertEqual(self.solve(start=24)['path'][-1], 1272000)

    def test_independent_enumeration(self):
        for start in [21, 23, 30]:
            for goal in range(1150000, 1500000, 17001):
                oracle = []
                for dup in (0, 1):
                    for route in (0, 1):
                        day = 16800 + (900*8 if not dup else 0) + (2400+600*(1-dup))*(3 if route else 8)
                        total = 48000*(start-1) + day*(31-start)
                        oracle.append((max(0, total-goal), dup+route, dup+2*route, total))
                self.assertEqual(self.solve(goal=goal, start=start)['best']['cost'], min(oracle)[-1])

    def test_alternatives(self):
        self.assertEqual(self.solve('Healthy')['current']['actions'], [])
        self.assertEqual(self.solve('Tight budget')['current']['gap'], 100000)
        self.assertEqual(self.solve('Quality failure')['current']['actions'], ['skip'])
        self.assertTrue(self.solve(protect='Triage', actions=['Swift'])['changed'])
        with patch.dict(POLICY['Swift'], fee=100, earliest=22):
            self.assertEqual(self.solve()['current']['actions'], ['skip'])
            self.assertEqual(self.solve(start=22)['current']['cost'], 1224100)
        for case in ('Stale', 'Incomplete'):
            with self.assertRaises(ValueError):
                self.solve(case)

from decisions.closing import invoice


class Close(unittest.TestCase):
    def test_independent_invoice(self):
        src = fixture(stage=3)
        result = invoice(src)
        self.assertEqual(result['totals'], [['USD', '12,120.00']])
        self.assertTrue(all(r[-1] == 'Matched' for r in result['rows']))
        self.assertFalse(result['verified'])
        self.assertIn('Mismatch', [r[-1] for r in invoice(fixture('Corrected', 3))['rows']])

    def test_exceptions(self):
        src = fixture(stage=3)
        result = invoice(src, 'Exceptions')
        self.assertEqual(result['totals'][0][1], '12,128.00')
        self.assertEqual(len(result['duplicates']), 1)
        self.assertIn('Unmatched charge', str(result))
        with self.assertRaisesRegex(ValueError, 'Conflicting'):
            invoice(src, 'Conflict')

from decisions.ownership import allocate, limits, DEFAULT_RULE, DEFAULT_LIMITS


class Ownership(unittest.TestCase):
    def test_allocation_conserves_cents(self):
        src = fixture()
        for rule in [None, DEFAULT_RULE, dict(DEFAULT_RULE, product=0, service=0),
                     dict(DEFAULT_RULE, effective=8, mode='Measured')]:
            m = allocate(src, rule)['totals']
            self.assertEqual(m['Product']+m['Service']+m['unassigned']+m['shared'], 960000)
        self.assertEqual(m['allocated'], 4200*13)

    def test_limits(self):
        a, b, key = limits(fixture(), DEFAULT_LIMITS)
        self.assertEqual((a['scope'], b['scope'], key['scope']), ('Product', 'Company', None))
        self.assertEqual(a['crossed'], '2025-06-17')
        rules = {**DEFAULT_LIMITS, 'Alex Kim': 900000, 'Service key': 4200}
        a, b, key = limits(fixture(), rules)
        self.assertFalse(a['crossed'])
        self.assertEqual(key['crossed'], '2025-06-01')

from decisions.plans import freeze, update, review

ASSIGN = dict(owner='Alex Kim', due=21, review=27, context='Incident')


class Review(unittest.TestCase):
    def test_frozen_path(self):
        src = fixture()
        m = summarize(src)
        plan = freeze(ASSIGN, search(src, m, 'June', {}), m, 0)
        update(plan, 0, 20, 'Accepted', 'Confirmed')
        update(plan, 1, 27, 'In review', 'Checking')
        self.assertEqual(len(review(plan, src, m, 0)['history']), 2)
        with self.assertRaises(ValueError):
            update(plan, 0, 20, 'Closed', 'Backdate')
        src = fixture(stage=1)
        m = summarize(src)
        r = review(plan, src, m, 1)
        self.assertEqual((m['spend'], r['planned'], r['drift']), (1138500, 1128000, 10500))
        self.assertEqual(r['driver'], dict(id='answer', workload='Customer replies', amount=10500))
        self.assertEqual(r['safe'], 20500)
        self.assertEqual(r['observed']['answer']-r['expected']['answer'], 10500)
        model = search(src, m, 'June', {})
        self.assertEqual((model['safe'], model['normal'], model['best']['gap']), (20500, 1215000, 15000))
        src = fixture(stage=2)
        self.assertEqual(review(plan, src, summarize(src), 2)['toBaseline'], 225000)

import tempfile
from pathlib import Path
from decisions.service import handle


class Session(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'test.db'

    def call(self, **req):
        return handle(self.path, req)

    def test_no_future(self):
        a = self.call()
        self.assertEqual(len(a['alerts']), 1)
        self.assertEqual(a, self.call())
        self.assertTrue(self.call(op='status',version=a['version'])['current'])
        later = self.call(stage=3)
        self.assertFalse(self.call(op='status',version=a['version'])['current'])
        self.assertTrue(later['invoice'])
        early = self.call()
        self.assertTrue(early['metrics']['rewind'])
        self.assertNotIn('2025-06-21', json.dumps(early))
        self.assertIsNone(early['invoice'])
        with self.assertRaises(ValueError):
            self.call(op='save', version=a['version'], **ASSIGN)

    def test_rollback(self):
        a = self.call()
        with self.assertRaises(ValueError):
            self.call(op='allocate', version=a['version'], allocation={})
        self.assertEqual(a, self.call())
        b = self.call(op='allocate', version=a['version'], allocation=DEFAULT_RULE)
        c = self.call(op='undo', version=b['version'])
        self.assertEqual(a['totals'], c['totals'])
        self.call(op='restart', version=c['version'])
        self.assertEqual(self.call()['run'], 2)

    def test_isolated_import(self):
        s = self.call(op='example')
        preview = self.call(op='preview', source=s)
        req = dict(op='import', source=s, token=preview['token'])
        self.assertEqual(self.call(**req), self.call(**req))
        s['budget'] += 1
        with self.assertRaises(ValueError):
            self.call(**req)
        self.assertEqual(self.call(case='Imported')['budget'], 1200000)
        with self.assertRaises(ValueError):
            self.call(case='Imported', stage=1)


class Timing(unittest.TestCase):
    def test_calendar(self):
        src = fixture()
        result = search(src, summarize(src), 'June', {'start': 25})
        for point in result['calendar']:
            self.assertEqual(point['delta'], (point['day']-25)*24000)
            self.assertEqual(point['gap'], (point['day']-21)*24000)

from decisions.analysis import spikes


class Spike(unittest.TestCase):
    def test_flat_overall_hides_a_cohort_spike(self):
        alert, = spikes(fixture())
        self.assertEqual((alert['ref'], alert['delta']), ('2025-06-20/shared', 3000))
        self.assertEqual(alert['typical'], 4200)
        self.assertEqual(sum(alert['series']), 7*4200-3000)


class RateVersion(unittest.TestCase):
    def test_observed_model_changes_only_in_followup(self):
        self.assertNotIn('Swift', {r['model'] for r in records(fixture())})
        later = [r for r in records(fixture(stage=1)) if r['id']=='batch']
        self.assertEqual(later[-1]['rateId'], 'Swift-3c')
        self.assertEqual(later[-8]['rateId'], 'Atlas-8c')

from decisions.optimizer import sensitivity


class Sensitivity(unittest.TestCase):
    def test_reprice_demand(self):
        src = fixture()
        low, mid, high = sensitivity(src, summarize(src), 'June', {}, 80, 120)
        self.assertEqual((low['latest'], mid['latest'], high['latest']), (23, 21, None))
        self.assertEqual(high['gap'], 48000)
        self.assertEqual(high['baseline'], 1536000)
        with self.assertRaises(ValueError):
            sensitivity(src, summarize(src), 'June', {}, 120, 80)


class Eligibility(unittest.TestCase):
    def test_conflicts_and_untouched_cohorts(self):
        src = fixture()
        m = summarize(src)
        with self.assertRaises(ValueError):
            search(src, m, 'June', dict(actions=['Swift', 'Lite']))
        for demand in (50, 87, 100, 140, 150):
            model = search(src, m, 'June', dict(demand=demand))
            for pick in model['choices']:
                for key in ('answer', 'unknown', 'shared', 'retry'):
                    self.assertEqual(pick['byId'][key], model['base']['byId'][key])
