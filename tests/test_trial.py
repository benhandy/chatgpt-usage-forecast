"""Exact what-if replay, eligibility and propagation of one scoped intervention."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evidence.follow import synthetic_validation
from opportunities import service, trial
from opportunities.fixtures import demo


def qualified(key='triage'):
    data = demo()
    terms = data['terms'][key]
    terms['evaluation'] = synthetic_validation(terms['evaluation'], key)
    return data


def book(data, current='2025-07-01', strict=True):
    return dict(service.book(data, current, strict=strict), simulated=True)


def snapshot(v):
    return [v['fingerprint'], v['current']]


def intent(v, percent=50, key='triage', action='route'):
    return dict(base=v['fingerprint'], id=key, action=action, percent=percent)


def curve(v, key='triage', action='route'):
    return service.dispatch(None, dict(op='trial', id=key, action=action, snapshot=snapshot(v)), v)


class TrialEconomics(unittest.TestCase):
    def test_replay_each_step_including_loss_break_even_and_gain(self):
        for setup, first in [(100, 17), (592, None), (700, None)]:
            data = qualified()
            data['terms']['triage'].update(routeFee=setup * 10**6)
            result = curve(book(data))
            self.assertEqual(result['first'], first)
            self.assertEqual(len(result['steps']), 101)
            for pct, step in enumerate(result['steps']):
                fee = setup * 10**6 if pct else 0
                moved, back = 80 * pct, 4 * pct
                cost = (10000 - moved + back) * 120000 + moved * 40000
                self.assertEqual((step['routed'], step['fallbacks']), (moved, back))
                self.assertEqual((step['after'], step['fee'], step['net']),
                                 (cost, fee, 1200000000 - cost - fee))
                self.assertEqual(step['stress']['Double setup'], step['net'] - fee)

    def test_settle_the_whole_contract_before_charging_setup(self):
        for terms, half, full in (
                (dict(tier=80000, tail=5000, minimum=680000000), 1052000000, 880000000),
                (dict(pool=20000, minimum=710000000), 910000000, 910000000)):
            data = qualified()
            data['terms']['triage'].update(fixed=200000000, **terms)
            steps = curve(book(data))['steps']
            self.assertEqual(steps[0]['after'], 1200000000)
            self.assertEqual(steps[50]['after'], half)
            self.assertEqual(steps[100]['after'], full)
            self.assertEqual(steps[100]['net'], 1200000000 - full - 100000000)

    def test_a_single_micro_can_clear_setup_before_a_final_extra_fallback(self):
        data = qualified()
        next(r for r in data['evidence']['rows'] if r['id'] == 'triage')['eligible'] = 21
        data['terms']['triage']['routeFee'] = 1479999
        v = book(data)
        result = curve(v)
        self.assertEqual(result['first'], 96)
        self.assertEqual(result['steps'][96]['net'], 1)
        self.assertEqual(result['steps'][100]['net'], -39999)
        scoped = trial.select(v, intent(v, 96))
        self.assertEqual(scoped['benefit'], 1)
        self.assertFalse(next(r for r in scoped['rows'] if r['pick'])['reasons'])
        with self.assertRaises(ValueError):
            trial.select(v, intent(v, 100))

    def test_overlap_delay_rounding_and_both_setup_fees(self):
        data = qualified('extract')
        data['terms']['extract']['activationDays'] = 7
        steps = curve(book(data), 'extract', 'both')['steps']
        for pct, step in enumerate(steps):
            skipped = 1500 * pct * 23 // 3000
            routed = (3000 - 500) * pct * 23 // 3000
            back = (routed + 19) // 20
            self.assertEqual((step['skipped'], step['routed'], step['fallbacks']),
                             (skipped, routed, back))
            expense = (6000 - skipped - routed + back) * 120000 + routed * 40000
            self.assertEqual(step['after'], expense)
            self.assertEqual(step['fee'], 120000000 if pct else 0)

    def test_curves_never_bypass_evidence(self):
        data = demo()
        data['terms']['triage']['evaluation'] = None
        data['terms']['digest']['attested'] = False
        v = book(data)
        self.assertEqual(curve(v)['steps'][100]['net'], 492000000)
        self.assertEqual(curve(v, 'research')['steps'][100]['net'], -140000000)
        for key, action in [('digest', 'clean'), ('digest', 'route'), ('extract', 'both'),
                            ('workspace', 'route'), ('shared', 'clean'), ('absent', 'route')]:
            with self.assertRaises(ValueError):
                curve(v, key, action)
        for key, action in [('triage', 'route'), ('contract', 'route'), ('extract', 'both')]:
            with self.assertRaises(ValueError):
                trial.select(v, intent(v, 100, key, action))
        clean = trial.select(v, intent(v, 100, 'extract', 'clean'))
        self.assertEqual(clean['benefit'], 160000000)
        data['terms']['triage'].update(rollout=0, candidateUnits=10**12)
        with self.assertRaisesRegex(ValueError, 'precision'):
            curve(book(data))

    def test_contract_limit_is_distinct_from_financial_threshold(self):
        data = qualified()
        data['terms']['triage']['rollout'] = 10
        v = book(data)
        self.assertEqual(curve(v)['first'], 17)
        for pct in (None, -1, 0, True, 10.0, '10', 10, 17, 100, 101):
            with self.assertRaises(ValueError):
                trial.select(v, intent(v, pct))
        for update in (dict(base='other'), dict(action='hold'), dict(net=1), dict(id=[])):
            with self.assertRaises(ValueError):
                trial.select(v, dict(intent(v), **update))
        for update in (dict(snapshot=[]), dict(selection=intent(v)), dict(action='hold'), dict(fee=0)):
            with self.assertRaises(ValueError):
                trial.curve(v, dict(dict(op='trial', snapshot=snapshot(v), id='triage', action='route'),
                                    **update))


class TrialDecision(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'trial.db'
        self.data = qualified()
        self.v = book(self.data)
        self.settings = dict(budget=self.v['budget'], reserve=0, ceiling=None, exclude=[])

    def send(self, op, **kw):
        return service.dispatch(self.path, dict(op=op, **kw), self.v)

    def context(self, percent=50):
        selection = intent(self.v, percent)
        v = self.send('list', selection=selection)
        return dict(selection=selection, snapshot=snapshot(v), strategy='largest', constraints=self.settings)

    def test_review_preview_and_follow_share_one_action_and_all_charges(self):
        original = deepcopy(self.v)
        ctx = self.context()
        scoped = self.send('list', selection=ctx['selection'])
        self.assertEqual(self.v, original)
        self.assertEqual(scoped['amount'], 7940000000)
        self.assertEqual(scoped['benefit'], 196000000)
        self.assertEqual(scoped['residual'], 444000000)
        self.assertEqual([r['id'] for r in scoped['rows'] if r['pick']], ['triage'])
        result = self.send('overview', **ctx)
        plan = result['plans']['largest']
        self.assertEqual((plan['bill'], plan['fee']), (7744000000, 100000000))
        self.assertEqual(plan['stress'], curve(self.v)['steps'][50]['stress'])
        self.assertEqual(result['combinations'], 2)
        review = self.send('choice', **ctx, id='triage', operation='show')
        self.assertEqual(review['metrics']['planned'], 1004000000)
        preview = self.send('bundle-member-preview', **ctx, id='triage')
        self.assertEqual(preview['item']['routed'], 4000)
        with self.assertRaises(ValueError):
            self.send('bundle-member-preview', **ctx, id='digest')
        with self.assertRaises(ValueError):
            self.send('preview', id='digest', selection=ctx['selection'])
        follow = self.send('follow', **ctx, scenario='demand')
        self.assertEqual((follow['total'], follow['planned']), (1, 1004000000))
        self.assertIsNone(follow['verifiedSavings'])
        self.assertEqual(follow['status'], 'unresolved')

    def test_quote_is_bound_even_when_two_percentages_round_to_identical_calls(self):
        row = next(r for r in self.data['evidence']['rows'] if r['id'] == 'triage')
        row.update(eligible=20)
        self.data['terms']['triage'].update(routeFee=0)
        self.v = book(self.data)
        ctx, other = self.context(50), self.context(51)
        preview = self.send('bundle-preview', **ctx)
        self.assertEqual(preview['spec']['plan']['items'],
                         self.send('bundle-preview', **other)['spec']['plan']['items'])
        with self.assertRaises(ValueError):
            self.send('bundle-approve', **other, token=preview['token'])
        self.send('bundle-approve', **ctx, token=preview['token'])
        self.assertEqual(self.send('bundle-state', **other)['status'], 'stale')
        self.assertIsNone(self.send('archive', snapshot=other['snapshot'], selection=other['selection'])['saved'])
        self.v = book(self.data, '2025-08-01')
        with self.assertRaises(ValueError):
            self.send('list', selection=ctx['selection'])
        saved = self.send('archive', snapshot=snapshot(self.v))['saved']
        self.assertEqual(saved['selection'], ctx['selection'])
        stale = [ctx['snapshot'][0], self.v['current']]
        direct = self.send('archive', snapshot=stale, selection=ctx['selection'])['saved']
        self.assertEqual(direct, saved)
        self.assertEqual(saved['policy'], 'strict-v1')
        self.assertEqual(saved['plan'], preview['spec']['plan'])
        past = self.send('archived-follow', snapshot=snapshot(self.v), digest=saved['digest'], scenario='matched')
        self.assertEqual(past['planned'], saved['plan']['bill'] - 6740000000)
        self.data['evidence']['revision'] += 1
        self.v = book(self.data)
        self.assertIsNone(self.send('archive', snapshot=snapshot(self.v))['saved'])

    def test_legacy_approval_visible_only_for_historical_reconciliation(self):
        self.v = book(demo(), strict=False)
        ctx = dict(snapshot=snapshot(self.v), constraints=self.settings, strategy='largest')
        quote = self.send('bundle-preview', **ctx)
        receipt = self.send('bundle-approve', **ctx, token=quote['token'])['receipt']
        with self.assertRaises(ValueError):
            trial.select(self.v, intent(self.v))
        self.v = book(demo())
        ctx['snapshot'] = snapshot(self.v)
        state = self.send('bundle-state', **ctx)
        self.assertEqual(state['status'], 'stale')
        self.assertIsNone(state['receipt'])
        archived = self.send('archive', snapshot=snapshot(self.v))['saved']
        self.assertEqual(archived['digest'], receipt['digest'])
        self.assertEqual(archived['policy'], 'legacy-v1')
        self.assertNotIn('selection', archived)
