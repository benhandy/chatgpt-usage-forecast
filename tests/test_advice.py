"""Single-record policy against strict fixtures and an independent small-grid replay."""
from copy import deepcopy
from itertools import product
from random import Random
import unittest

from evidence.follow import synthetic_validation
from opportunities import advice, service, trial
from opportunities.fixtures import demo


TOTAL = 7_940_000_000
PREF = dict(goal='budget', explicit=True, slow=False)


def fixture(key='triage'):
    data = demo()
    terms = data['terms'][key]
    terms['evaluation'] = synthetic_validation(terms['evaluation'], key)
    return data


def book(data):
    return service.book(data, '2025-07-01', strict=True)


def record(view, key):
    return next(r for r in view['rows'] if r['id'] == key)


def choose(view, key='triage', *, budget=7_640_000_000, slow=False, goal='budget', **edits):
    settings = dict(dict(budget=TOTAL if budget is None else budget, reserve=0,
                         ceiling=None, exclude=[]), **edits)
    preference = dict(goal=goal, explicit=budget is not None, slow=slow)
    return advice.recommend(view, record(view, key), settings, preference)


class Advice(unittest.TestCase):
    def test_minimum_and_stress_use_the_same_recorded_bill(self):
        view = book(fixture())
        original = deepcopy(view)
        normal = choose(view)
        p, lower = normal['choice'], normal['previous']
        self.assertEqual((normal['status'], p['percent'], p['routed'], p['fallbacks']),
                         ('fit', 68, 5440, 272))
        self.assertEqual((p['bill'], p['gap'], p['after'] + p['fee']),
                         (7_637_440_000, -2_560_000, 897_440_000))
        self.assertEqual((lower['percent'], lower['gap']), (67, 3_360_000))
        self.assertEqual((p['slowPercent'], p['slowBill'], p['slowGap']),
                         (51, 7_738_080_000, 98_080_000))
        robust = choose(view, slow=True)
        q, lower = robust['choice'], robust['previous']
        self.assertEqual((q['percent'], q['slowPercent'], q['bill'], q['slowBill']),
                         (91, 68, 7_501_280_000, p['bill']))
        self.assertEqual((lower['percent'], lower['slowPercent'], lower['slowGap']),
                         (90, 67, 3_360_000))
        self.assertEqual(normal, choose(view))
        self.assertEqual(view, original)

    def test_no_budget_zero_budget_reserve_and_override(self):
        view = book(fixture())
        partial = choose(view, budget=view['budget'])
        full = partial['choice']
        self.assertEqual((partial['status'], full['percent'], full['bill'], full['gap']),
                         ('partial', 100, 7_448_000_000, 148_000_000))
        self.assertEqual(choose(view, budget=TOTAL)['reason'], 'met')
        self.assertEqual(choose(view, budget=TOTAL, goal='savings')['choice']['net'], 492_000_000)
        self.assertEqual(choose(view, budget=TOTAL, reserve=300_000_000), choose(view))
        self.assertEqual(choose(view, budget=0, reserve=1)['choice']['gap'], 7_448_000_001)
        v = book(dict(fixture(), budget=None))
        save = choose(v, budget=None, goal='savings')
        self.assertEqual((save['status'], save['choice']['net']), ('save', 492_000_000))
        self.assertIsNone(save['target'])
        self.assertIsNone(save['choice']['slowGap'])

    def test_constraints_and_break_even(self):
        for cap, fee, slow, why in ((0, 100, False, 'cap'), (16, 100, False, 'cap'),
                                    (17, 100, True, 'slow'), (100, 592, False, 'cost'),
                                    (100, 700, False, 'cost')):
            data = fixture()
            data['terms']['triage'].update(rollout=cap, routeFee=fee * 10**6)
            a = choose(book(data), slow=slow)
            self.assertEqual((a['choice']['action'], a['reason'], a['breakEven']),
                             ('hold', why, fee == 592))
        view = book(fixture())
        self.assertEqual(choose(view, exclude=['triage'])['reason'], 'excluded')
        self.assertEqual(choose(view, ceiling=99_999_999)['reason'], 'ceiling')
        self.assertEqual(choose(view, ceiling=100_000_000)['status'], 'fit')

    def test_a_losing_cap_can_hide_a_one_micro_fit(self):
        data = fixture()
        data['terms']['triage']['routeFee'] = 1_479_999
        data['evidence']['rows'][0]['eligible'] = 21
        view = book(data)
        self.assertIsNone(record(view, 'triage')['pick'])
        answer = choose(view, budget=TOTAL-1)
        p = answer['choice']
        self.assertEqual((p['percent'], p['routed'], p['net'], p['gap']), (96, 20, 1, 0))
        self.assertEqual((answer['previous']['percent'], answer['previous']['routed']), (95, 19))
        self.assertEqual(choose(view, budget=TOTAL-2)['status'], 'partial')
        self.assertEqual(choose(view, slow=True)['reason'], 'slow')
        scoped = trial.select(view, dict(id='triage', base=view['fingerprint'],
                                         action=p['action'], percent=p['percent']))
        self.assertEqual(scoped['benefit'], 1)

    def test_same_planned_cohort_can_have_different_stressed_outcomes(self):
        data = fixture()
        data['terms']['triage']['routeFee'] = 0
        data['evidence']['rows'][0]['eligible'] = 4
        view = book(data)
        normal = choose(view, budget=TOTAL - 40_000)
        robust = choose(view, budget=TOTAL - 40_000, slow=True)
        p, lower = robust['choice'], robust['previous']
        self.assertEqual(normal['choice']['percent'], 50)
        self.assertEqual((p['percent'], lower['percent']), (67, 66))
        self.assertEqual((p['routed'], lower['routed']), (2, 2))
        self.assertEqual((p['slowNet'], lower['slowNet']), (40_000, -40_000))

    def test_a_cheaper_supported_switch_can_lose_on_calls_changed(self):
        data = fixture('extract')
        data['terms']['extract']['routeFee'] = 0
        view = book(data)
        p = choose(view, 'extract', budget=TOTAL - 100_000_000)['choice']
        self.assertEqual((p['action'], p['percent'], p['skipped']), ('clean', 67, 1005))
        plans = {p['action']: p for p in record(view, 'extract')['plans']}
        self.assertGreater(plans['route']['net'], plans['clean']['net'])
        best = choose(view, 'extract', goal='savings')['choice']
        self.assertEqual((best['action'], best['skipped'], best['routed']), ('both', 1500, 2500))
        self.assertEqual(choose(view, 'extract', goal='savings', ceiling=0)['choice']['action'],
                         'route')

    def test_a_blocked_switch_cannot_displace_an_independent_cleanup(self):
        for problem in ('missing', 'age', 'offset', 'validation'):
            data = fixture('extract')
            terms = data['terms']['extract']
            evaluation = terms['evaluation']
            terms['routeFee'] = 0
            if problem == 'missing':
                terms['evaluation'] = None
            elif problem == 'age':
                evaluation['tested'] = '2025-05-31'
            elif problem == 'offset':
                evaluation['pairs'][0]['candidate'] = False
                evaluation['pairs'][1]['base'] = False
            else:
                del evaluation['validation']
            view = book(data)
            self.assertGreater(record(view, 'extract')['projection']['net'], 160_000_000)
            self.assertEqual(choose(view, 'extract')['choice']['action'], 'clean')
            terms['attested'] = False
            self.assertEqual(choose(book(data), 'extract')['reason'], 'quality')

    def test_shared_and_unpriced_records_and_identical_model_names(self):
        data = fixture()
        a, b = data['evidence']['rows'][:2]
        b['account'] = a['account']
        self.assertEqual(choose(book(data))['status'], 'fit')  # Separate providers.
        b.update(provider=a['provider'], product=a['product'])
        self.assertEqual(choose(book(data))['reason'], 'evidence')
        del data['terms']['triage']
        b.update(account='another')
        self.assertEqual(choose(book(data))['reason'], 'evidence')

    def test_preferences_fail_closed_and_legacy_and_scoped_views_are_refused(self):
        for pref in (None, {}, [], dict(PREF, slow=0), dict(PREF, explicit=1),
                     dict(PREF, explicit=False), dict(PREF, goal=[]), dict(PREF, fee=1)):
            with self.assertRaises(ValueError):
                advice.validate(pref)
        view = book(fixture())
        for v in (dict(view, policy='legacy-v1'), dict(view, selection={})):
            with self.assertRaises(ValueError):
                choose(v)
        with self.assertRaisesRegex(ValueError, 'precision'):
            choose(view, budget=0, reserve=2**53 - 1)

    def test_cross_record_ties_and_slow_savings(self):
        a = choose(book(fixture()))

        def rank(key='a', status='fit', **updates):
            item = dict(a['choice'], **updates)
            return advice.rank(dict(a, id=key, status=status, choice=item, slow=True))

        self.assertLess(rank(), rank(skipped=1, net=600_000_000))
        self.assertLess(rank(skipped=1, routed=5439, fee=200_000_000), rank())
        self.assertLess(rank(fee=1, net=1), rank())
        self.assertLess(rank(net=400_000_000, percent=99), rank())
        self.assertLess(rank('z', percent=67), rank())
        self.assertLess(rank(), rank('b'))
        self.assertLess(rank(), rank(status='partial'))
        self.assertLess(rank(status='partial'), rank(status='keep'))
        self.assertLess(rank(status='save'), rank(status='save', net=500_000_000, slowNet=1))
        self.assertLess(rank(status='save', routed=5439), rank(status='save'))


def independent_price(row, terms, action, pct):
    """The extract fixture has 6,000 original calls, 30 days and a 5% fallback rate."""
    available = pct * max(0, 30 - terms['activationDays'])
    skipped = 0 if action == 'route' else row['duplicates'] * available // 3000
    eligible = row['eligible'] - (row['overlap'] if action == 'both' else 0)
    moved = 0 if action == 'clean' else eligible * available // 3000
    back = (moved + 19) // 20
    units = 72000 - 12 * (skipped + moved - back) + terms['candidateUnits'] * moved
    fee = (terms['cleanFee'] if skipped else 0) + (terms['routeFee'] if moved else 0)
    variable = max(0, units - terms['pool']) * 10000
    if terms['tier'] and units > terms['tier']:
        variable += (units - terms['tier']) * (terms['tail'] - 10000)
    cost = terms['fixed'] + max(variable, terms['minimum']) + fee
    return skipped, moved, back, fee, 720_000_000 - cost


def exhaustive(row, terms, need, slow, ceiling):
    options = []
    for action, pct in product(('clean', 'route', 'both'), range(1, terms['rollout'] + 1)):
        skipped, moved, back, fee, net = independent_price(row, terms, action, pct)
        if action == 'both' and (not skipped or not moved):
            continue
        if ceiling is not None and fee > ceiling:
            continue
        stress = independent_price(row, terms, action, pct * 3 // 4)[-1]
        reduction = min(net, stress) if slow else net
        if reduction <= 0:
            continue
        options.append((action, pct, skipped, moved, back, fee, net, stress, reduction))
    if not options:
        return 'hold', 0, 0, 0, 0, 0, 0, 0
    fits = [o for o in options if need and o[-1] >= need]
    if fits:
        return min(fits, key=lambda o: (o[2]+o[3], o[3], o[5], -o[6], o[1], o[0]))[:-1]
    return min(options, key=lambda o: (-o[-1], o[2]+o[3], o[3], o[5], o[1], o[0]))[:-1]


class SmallContracts(unittest.TestCase):
    def check_contract(self, data, need, ceiling=None):
        row = data['evidence']['rows'][1]
        terms = data['terms']['extract']
        view = book(data)
        for slow, gap in product((True, False), (need, None)):
            answer = choose(view, 'extract', budget=TOTAL-gap if gap else None, slow=slow,
                            goal='budget' if gap else 'savings', ceiling=ceiling)
            actual = answer['choice']
            expected = exhaustive(row, terms, gap, slow, ceiling)
            fields = 'action percent skipped routed fallbacks fee net slowNet'.split()
            self.assertEqual(tuple(actual[k] for k in fields), expected)
            if expected[0] != 'hold':
                selected = trial.select(view, dict(id='extract', action=actual['action'],
                                                   percent=actual['percent'], base=view['fingerprint']))
                self.assertEqual(selected['benefit'], expected[6])
                if gap:
                    fits = expected[6] >= gap and (not slow or expected[7] >= gap)
                    self.assertEqual(answer['status'], 'fit' if fits else 'partial')

    def test_all_small_eligible_duplicate_and_overlap_counts(self):
        data = fixture('extract')
        data['terms']['extract'].update(routeFee=0, cleanFee=0)
        for eligible, duplicates in product(range(5), repeat=2):
            for overlap in range(1 + min(eligible, duplicates)):
                data['evidence']['rows'][1].update(eligible=eligible, duplicates=duplicates,
                                                   overlap=overlap)
                with self.subTest(counts=(eligible, duplicates, overlap)):
                    self.check_contract(data, 120000)

    def test_seeded_delay_pool_minimum_tier_and_fee_replay(self):
        rng = Random(7421)
        for case in range(40):
            data = fixture('extract')
            terms = data['terms']['extract']
            accounts = (dict(), dict(pool=24000, fixed=240_000_000),
                        dict(tier=48000, tail=5000, fixed=120_000_000))
            terms.update(**rng.choice(accounts))
            terms.update(activationDays=rng.randint(0, 20), rollout=rng.randint(0, 100),
                         minimum=rng.randint(0, 480_000_000), candidateUnits=rng.randint(1, 14),
                         routeFee=rng.randint(0, 30_000_000), cleanFee=rng.randint(0, 20_000_000))
            with self.subTest(case=case):
                self.check_contract(data, rng.randint(1, 120_000_000),
                                    rng.choice([None, 20_000_000, 30_000_000]))
