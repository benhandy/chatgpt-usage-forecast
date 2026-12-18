"""Ordinary exports must keep declarations, observed counts and tests separate."""
import json
from unittest import TestCase

from evidence.operational import assess, role


class FactsTest(TestCase):
    def setUp(self):
        self.deployment = dict(deploymentid='change-secret', project='one', status='Deployed',
                               targetpercent='68', effectiveat='2026-03-08T23:50:00-04:00')
        self.traffic = dict(deploymentid='change-secret', project='two', eligible='8000',
                            switched='4080', returns='204')
        self.checks = [dict(caseid='champion', baselinepass='True', candidatepass='false', critical='yes'),
                       dict(caseid='challenger', baselinepass='0', candidatepass='1', critical='0')]

    def test_structural_roles(self):
        self.assertEqual(role(self.checks[0]), 'quality')
        self.assertEqual(role(self.deployment), 'deployment')
        self.assertEqual(role(self.traffic), 'routing')
        self.assertEqual(role(['date', 'project', 'model', 'tokens']), 'usage')
        self.assertIsNone(role(['model', 'project', 'deploymentid']))
        self.assertIsNone(role({**self.traffic, **self.checks[0]}))

    def test_separate_observations(self):
        tables = dict(deployment=[self.deployment], invoice=[{}])
        public, candidate = assess(tables)
        self.assertIsNone(candidate)
        self.assertIn('68%', public['summary'])
        self.assertIn('2026-03-09', str(public['facts']))
        self.assertIn('routing', public['next'])
        tables['routing'] = [self.traffic]
        public, candidate = assess(tables)
        self.assertIn('51%', public['summary'])
        self.assertIn('quality', public['next'])
        self.assertIsNone(candidate)
        tables['quality'] = [*self.checks, {}]
        public, candidate = assess(tables)
        self.assertTrue(public['critical'])
        self.assertIn('1 new failure', str(public['facts']))
        self.assertIn('1 gain', str(public['facts']))
        self.assertNotIn('change-secret', json.dumps(public))
        self.assertNotIn('champion', json.dumps(public))
        self.assertIsNone(candidate)

    def test_no_guessed_time_or_rounded_share(self):
        del self.deployment['targetpercent']
        public, _ = assess(dict(deployment=[dict(self.deployment, plannedshare='0.68',
                                                  effectiveat='2026-03-08T23:50:00')]))
        self.assertIn('offset', str(public['facts']))
        self.assertNotIn('%', public['summary'])
        for row in [dict(self.traffic, eligible='8001'), dict(self.traffic, returns='5000'),
                    dict(self.traffic, eligible='0'), dict(self.traffic, eligible='1.2e4')]:
            public, _ = assess(dict(routing=[row]))
            self.assertNotIn('%', public['summary'])
        public, _ = assess(dict(deployment=[self.deployment, dict(self.deployment, status='Rolled back')]))
        self.assertIn('rolled-back', public['summary'])

    def test_usage_is_not_a_price(self):
        public, _ = assess(dict(usage=[dict(requests='10000', tokens='870000', cost='0.5')]))
        self.assertIn('10,000 requests', public['summary'])
        self.assertIn('870,000 tokens', public['summary'])
        self.assertNotIn('0.5', str(public))
