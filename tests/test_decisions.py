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
