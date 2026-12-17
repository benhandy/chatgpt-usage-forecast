"""A comparison must never change the original proposal or assume constant fees."""
from copy import deepcopy
import unittest

from opportunities.decision import rollout_comparisons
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
        self.assertEqual(result['alternative'], dict(bill='7825000000', delta='-55040000',
                                                       headroom='75000000', fee='20000000',
                                                       reductions={'extract':'115000000'}))

    def test_absent_and_unaffordable_actions(self):
        self.assertNotIn('fewest', self.compare(budget=7940000000))
        self.assertEqual(self.compare(ceiling=0), {})
        self.assertEqual(rollout_comparisons({'rows': []}, {'fewest': None}), {})

    def test_loss_can_push_a_bill_over_the_javascript_integer_limit(self):
        data = demo()
        data['evidence']['rows'][-1]['amount'] = '9007191624.740991'
        data['evidence']['statement'] = '9007199254.740991'
        data['terms']['triage']['routeFee'] = 500000000
        result = self.compare(data, budget=9007199204740991, exclude=['extract','digest'])
        self.assertEqual(result['fewest']['bill'], '9007199310740991')
