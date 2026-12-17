"""A comparison must never change the original proposal or assume constant fees."""
from copy import deepcopy
import unittest

from opportunities.decision import included_work, rollout_comparisons
from opportunities.fixtures import demo
from opportunities.portfolio import solve
from opportunities.service import book


class Rollout(unittest.TestCase):
    def compare(self, data=None, budget=7300000000, reserve=0, **settings):
        view = book(data or demo(), '2025-07-01')
        options = dict(budget=budget, reserve=reserve, ceiling=None, exclude=[])
        plans = solve(view, dict(options, **settings))['plans']
        original = deepcopy(plans)
        result = rollout_comparisons(view, plans)
        self.assertEqual(plans, original)
        return result

    def test_setup_once_and_remaining_budget(self):
        result = self.compare(reserve=12000000)
        effects = result['fewest'].pop('effects')
        self.assertEqual(effects, {
            'triage': dict(routed=6000, skipped=0, fallbacks=300, fee='100000000', billDelta='148000000'),
            'extract': dict(routed=0, skipped=1125, fallbacks=0, fee='20000000', billDelta='45000000')})
        for key, case in result.items():
            rows = effects if key == 'fewest' else case['effects']
            self.assertEqual(sum(int(e['billDelta']) for e in rows.values()), int(case['delta']))
            self.assertEqual(sum(int(e['fee']) for e in rows.values()), int(case['fee']))
        self.assertEqual(result['fewest'], dict(bill='7481000000', delta='193000000',
                                                  headroom='-193000000', fee='120000000',
                                                  reductions={'triage':'344000000','extract':'115000000'}))
        self.assertEqual(result['step']['bill'], '7393000000')
        self.assertEqual(result['largest']['headroom'], '-66280000')
        self.assertEqual(result['alternative']['bill'], '7442280000')

    def test_zero_eligible_call_after_rounding_removes_routing_fee(self):
        data = demo()
        next(r for r in data['evidence']['rows'] if r['id']=='extract')['eligible'] = 501
        result = self.compare(data, budget=7900000000, exclude=['digest', 'triage'])
        self.assertEqual(result['alternative'].pop('effects'), {
            'extract': dict(routed=0, skipped=1125, fallbacks=0, fee='20000000', billDelta='-55040000')})
        self.assertEqual(result['alternative'], dict(bill='7825000000', delta='-55040000',
                                                       headroom='75000000', fee='20000000',
                                                       reductions={'extract':'115000000'}))

    def test_cohorts_use_whole_adoption_points_and_activation_days(self):
        data = demo()
        data['terms']['triage'].update(rollout=87, activationDays=3)
        row = self.compare(data)['largest']['effects']['triage']
        # 87% becomes 65%, then 27 of 30 active days. Round fallback calls up.
        self.assertEqual((row['routed'], row['fallbacks']), (4680, 234))

    def test_absent_and_unaffordable_actions(self):
        self.assertNotIn('fewest', self.compare(budget=7940000000))
        self.assertEqual(self.compare(ceiling=0), {})
        self.assertEqual(rollout_comparisons({'rows': []}, {'fewest': None}), {})

    def test_allowance_requires_verified_terms_and_a_real_setup_loss(self):
        data = demo()
        def example():
            return included_work(book(data, '2025-07-01'))
        self.assertEqual(example(), dict(id='research', amount=3200000000, fee=140000000,
                                         before=780000, after=373000, pool=900000))
        terms = data['terms']['research']
        terms.update(pool=0, minimum=3200000000, fixed=0)
        self.assertIsNone(example())  # A minimum can also produce identical bills.
        terms.update(pool=900000, fixed=3200000000, minimum=0, routeFee=0)
        self.assertIsNone(example())
        terms.update(routeFee=140000000, evaluation=None)
        self.assertIsNone(example())
        self.assertIsNone(included_work(book(demo(), '2026-07-01')))

    def test_loss_can_push_a_bill_over_the_javascript_integer_limit(self):
        data = demo()
        data['evidence']['rows'][-1]['amount'] = '9007191624.740991'
        data['evidence']['statement'] = '9007199254.740991'
        data['terms']['triage']['routeFee'] = 500000000
        result = self.compare(data, budget=9007199204740991, exclude=['extract','digest'])
        self.assertEqual(result['fewest']['bill'], '9007199310740991')
