"""Prospective bills on an already achieved rollout, including discrete boundaries."""
from copy import deepcopy
import unittest

from opportunities.continuation import forecast
from opportunities.fixtures import demo
from opportunities.portfolio import MAX


def replay(row, terms, *, action='route', percent=68, other=6_740_000_000,
           budget=7_500_000_000, reserve=0, ceiling=None, excluded=False,
           goal='budget', slow=False, fee=0):
    settings = dict(budget=0 if budget is None else budget, reserve=reserve,
                    ceiling=ceiling, exclude=[row['id']] if excluded else [])
    pref = dict(goal=goal, explicit=budget is not None, slow=slow)
    return forecast(row, terms, action, percent, other, settings, pref, fee)


class Continuation(unittest.TestCase):
    def setUp(self):
        data = demo()
        self.row = data['evidence']['rows'][0]
        self.terms = dict(data['terms']['triage'], days=30, activationDays=5)

    def quote(self, **kw):
        return replay(self.row, self.terms, **kw)

    def test_active_share_and_sunk_costs_stay_fixed(self):
        original = deepcopy((self.row, self.terms))
        hold = self.quote(budget=7_640_000_000)
        self.assertEqual((hold['status'], hold['percent'], hold['bill'], hold['fee']),
                         ('hold', 68, 7_537_440_000, 0))
        self.assertEqual(self.quote(percent=67, budget=7_640_000_000)['percent'], 67)
        answer = self.quote()
        self.assertEqual(answer, dict(
            status='expand', percent=75, current=7_537_440_000, bill=7_496_000_000,
            slowPercent=73, slowBill=7_507_840_000, target=7_500_000_000,
            extra=560, benefit=41_440_000, fee=0,
            previous=dict(percent=74, bill=7_501_920_000, slowBill=7_513_760_000)))
        self.assertEqual(self.quote(budget=7_640_000_000, reserve=140_000_000), answer)
        self.assertEqual((self.row, self.terms), original)

    def test_only_the_increment_can_be_late(self):
        robust = self.quote(slow=True)
        self.assertEqual((robust['percent'], robust['slowPercent'], robust['slowBill']),
                         (78, 75, 7_496_000_000))
        self.assertEqual(robust['previous']['slowBill'], 7_501_920_000)
        small = self.quote(budget=7_532_520_000, fee=1_000_000)
        self.assertEqual((small['percent'], small['slowPercent'], small['slowBill']),
                         (69, 68, small['current'] + 1_000_000))
        self.assertEqual(small['previous']['bill'], small['current'])
        self.assertEqual(self.quote(budget=small['target'], fee=1_000_000, slow=True)['percent'], 70)

    def test_exact_new_fee_ceiling_and_hard_boundaries(self):
        exact = self.quote(fee=4_000_000, ceiling=4_000_000)
        self.assertEqual((exact['percent'], exact['bill'], exact['fee'], exact['benefit']),
                         (75, 7_500_000_000, 4_000_000, 37_440_000))
        self.assertEqual(self.quote(fee=4_000_001)['percent'], 76)
        for limits in (dict(fee=4_000_000, ceiling=3_999_999), dict(excluded=True)):
            blocked = self.quote(**limits)
            self.assertEqual((blocked['status'], blocked['percent'], blocked['fee']),
                             ('unreachable', 68, 0))
        self.terms['rollout'] = 74
        partial = self.quote()
        self.assertEqual((partial['status'], partial['percent'], partial['bill']),
                         ('unreachable', 74, 7_501_920_000))
        self.terms['rollout'] = 68
        self.assertEqual(self.quote()['status'], 'unreachable')

    def test_zero_target_and_savings_override_are_different(self):
        zero = self.quote(budget=0)
        self.assertEqual((zero['status'], zero['target'], zero['percent']),
                         ('unreachable', 0, 100))
        no_budget = self.quote(budget=None, goal='savings')
        self.assertEqual((no_budget['target'], no_budget['status'], no_budget['percent']),
                         (None, 'expand', 100))
        self.assertEqual(self.quote(goal='savings', budget=8_000_000_000)['bill'], 7_348_000_000)
        self.assertEqual(self.quote(goal='savings', fee=189_440_000)['status'], 'hold')
        self.terms.update(pool=120_000)
        self.assertEqual(self.quote(budget=0, other=0)['status'], 'hold')
        self.assertEqual(self.quote(goal='savings')['status'], 'hold')

    def test_rounded_return_at_the_cap_hides_a_one_micro_fit(self):
        # 20 switches require one fallback. 21 switches require two.
        self.row['eligible'] = 21
        answer = self.quote(percent=50, budget=7_939_319_999, fee=799_999)
        self.assertEqual((answer['status'], answer['percent'], answer['extra'], answer['benefit']),
                         ('expand', 96, 10, 1))
        self.assertEqual(answer['previous']['percent'], 95)
        self.assertGreater(answer['previous']['bill'], answer['current'])
        slow = self.quote(percent=50, budget=answer['target'], fee=799_999, slow=True)
        self.assertEqual((slow['status'], slow['percent']), ('unreachable', 50))

    def test_identical_planned_cohort_distinct_slow_cohort(self):
        self.row['eligible'] = 4
        normal = self.quote(percent=50, budget=7_939_880_000)
        robust = self.quote(percent=50, budget=normal['target'], slow=True)
        self.assertEqual((normal['percent'], robust['percent'], robust['slowPercent']),
                         (75, 84, 75))
        self.assertEqual(robust['previous']['percent'], 83)
        self.assertEqual(robust['previous']['bill'], robust['bill'])
        self.assertGreater(robust['previous']['slowBill'], robust['target'])

    def test_cleanup_and_combined_keep_the_chosen_action_and_remove_overlap_once(self):
        data = demo()
        row, terms = data['evidence']['rows'][1], data['terms']['extract']
        clean = replay(row, terms, action='clean', percent=40, other=0, budget=612_000_000)
        self.assertEqual((clean['current'], clean['percent'], clean['extra'], clean['benefit']),
                         (648_000_000, 60, 300, 36_000_000))
        both = replay(row, terms, action='both', percent=40, other=0, budget=501_000_000)
        # 300 newly removed, 500 newly switched, 25 extra attempts excluded.
        self.assertEqual((both['current'], both['percent'], both['extra'], both['benefit']),
                         (574_000_000, 60, 800, 73_000_000))
        self.assertEqual(both['previous']['bill'], 504_680_000)

    def test_recurring_loss_has_priority_over_budget_fit(self):
        self.terms.update(candidateUnits=12)
        loss = self.quote(budget=9_000_000_000)
        self.assertEqual((loss['status'], loss['percent'], loss['benefit']), ('loss', 68, 0))

    def test_small_contract_grid_across_a_tier_and_minimum(self):
        row = dict(self.row, requests=120, eligible=45, duplicates=35, overlap=20,
                   protected=60, outcomes=85)
        terms = dict(self.terms, rollout=96, price=2, baseUnits=5, candidateUnits=2,
                     fallbackBps=2500, fixed=7, minimum=890, tier=500, tail=1)
        for action in ('clean', 'route', 'both'):
            # Independently settle this small contract, including the 13 micro
            # unchanged charge. The first 500 units cost twice the excess rate.
            prices = {}
            for p in range(30, 97):
                clean = 35 * p // 100 if action != 'route' else 0
                switched = {'clean': 0, 'route': 45, 'both': 25}[action] * p // 100
                units = 600 - 5 * clean - 3 * switched + 5 * ((switched + 3) // 4)
                prices[p] = 13 + 7 + max(890, units + min(units, 500))
            for slow in (False, True):
                # With one nested cohort, the first fit minimizes exposure.
                # At equal savings, the first share costs the fewest changes.
                costs = {}
                for p in range(31, 97):
                    delayed = 30 + (p - 30) * 3 // 4
                    worst = max(prices[p], prices[delayed]) if slow else prices[p]
                    if worst + 2 < prices[30]:
                        costs[p] = worst + 2
                best = min(costs, key=costs.get)
                for budget in (None, *range(900, prices[30], 7)):
                    with self.subTest(action=action, slow=slow, budget=budget):
                        result = replay(row, terms, action=action, percent=30, other=13,
                                        budget=budget, fee=2, slow=slow,
                                        goal='savings' if budget is None else 'budget')
                        fits = [p for p in costs if budget is not None and costs[p] <= budget]
                        expected = min(fits) if fits else best
                        status = 'expand' if fits or budget is None else 'unreachable'
                        self.assertEqual((result['status'], result['percent'], result['bill']),
                                         (status, expected, prices[expected] + 2))

    def test_invalid_inputs_and_unsafe_results(self):
        for kw in (dict(fee=True), dict(fee=-1), dict(percent=True), dict(percent=101),
                   dict(action='unknown'), dict(slow=1), dict(budget=None),
                   dict(other=MAX), dict(fee=MAX), dict(reserve=MAX, budget=0)):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                self.quote(**kw)
        self.terms['independent'] = False
        with self.assertRaises(ValueError):
            self.quote()
