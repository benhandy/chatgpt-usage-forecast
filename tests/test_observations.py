import unittest

from evidence.follow import pair, synthetic_validation
from evidence.observations import assess, separate


class OutcomeChecks(unittest.TestCase):
    def setUp(self):
        b, later = pair(strict=True)
        self.t = b['terms']['triage']
        self.row = b['evidence']['rows'][0]
        window = later['evidence']
        self.period = window['start'], window['end'], window['end']
        self.after = synthetic_validation(self.t['evaluation'], 'later')
        self.after.update(tested=window['start'])
        self.after["pairs"][1]["baseMs"] += 7
        self.obs = dict(action='route', protectedTouched=0, started=window['start'],
                        lostTasks=None, evaluation=self.after)

    def read(self):
        return assess(self.row, self.t, self.obs, *self.period)

    def test_independent_and_reused(self):
        self.assertEqual(self.read()['status'], 'pass')
        self.after['pairs'][0]['id'] = self.t['evaluation']['pairs'][0]['id']
        self.assertEqual(self.read()['status'], 'unknown')

    def test_critical_and_offsetting_losses(self):
        self.after['pairs'][1]['base'] = False
        self.after['pairs'][2]['candidate'] = False
        q = self.read()
        self.assertEqual(q['passed'], q['base'])
        self.assertEqual((q['status'], q['lost']), ('fail', 1))
        self.after['pairs'][2]['critical'] = True
        self.assertEqual(self.read()['status'], 'critical')

    def test_unsupported_sample(self):
        self.after['pairs'] = self.after['pairs'][:200]
        self.assertNotEqual(self.read()['status'], 'pass')
        self.after['validation']['independent'] = False
        self.assertEqual(self.read()['status'], 'unknown')
        self.after['tested'] = self.t['evaluation']['tested']
        self.assertEqual(self.read()['status'], 'unknown')

    def test_cleanup_requires_its_own_audit(self):
        self.obs['action'] = 'both'
        self.assertEqual(self.read()['status'], 'unknown')
        self.obs['lostTasks'] = 1
        self.assertEqual(self.read()['status'], 'critical')
        self.obs.update(lostTasks=0, protectedTouched=1)
        self.assertEqual(self.read()['status'], 'critical')

    def test_invalid_wrapper(self):
        for extra in ({}, {'receipt': 'a'*64}, {'receipt': 'b'*64, 'observations':[{}]}):
            with self.assertRaises(ValueError):
                separate(dict(schema='follow-2', **extra))
