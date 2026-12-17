import tempfile
import unittest
from pathlib import Path

from evidence.review import investigate


class Review(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'state.db'
        self.view = dict(currency='USD', current='2025-07-01', revision=1,
                         fingerprint='first', workspace='w', source='api',
                         recorded='2025-07-01T00:00:00Z', totals=dict(statement_delta='0'))
        self.row = dict(start='2025-06-01', end='2025-07-01',
                        scope='triage', id='first', actor='p-12', owner='Ops',
                        requests=10000, retries=500, amount=1_200_000_000,
                        outcomes=10000, reasons=[],
                        pick=dict(after=608_000_000, fee=100_000_000, action='route'),
                        bridge=dict(reference=900_000_000, volume=300_000_000),
                        quality=dict(count=100, base=100, passed=99))

    def run_step(self, op='show', previous=None):
        return investigate(self.path, self.view, self.row, op, previous and previous['version'])

    def test_review_and_conflict(self):
        result = self.run_step()
        self.assertEqual(result['status'], 'open')
        self.assertEqual(result['due'], '2025-07-04')
        self.assertEqual(result, self.run_step())
        self.assertNotIn('p-12', str(result))
        self.assertEqual(result['metrics']['planned'], 708_000_000)
        self.assertEqual(result['metrics']['variance'], 0)
        self.assertEqual(result['metrics']['retryBps'], 500)
        self.assertEqual(result['metrics']['qualityDeltaBps'], -100)
        started = self.run_step('start', result)
        self.assertEqual(started['status'], 'reviewing')
        with self.assertRaises(ValueError):
            self.run_step('start', result)
        done = self.run_step('resolve', started)
        self.assertEqual(self.run_step()['status'], 'resolved')
        self.assertEqual(self.run_step('reopen', done)['status'], 'open')

    def test_changed_or_unrelated_view(self):
        started = self.run_step('start', self.run_step())
        self.view.update(fingerprint='changed', revision=2)
        with self.assertRaises(ValueError):
            self.run_step('resolve', started)
        self.row.update(start='2025-07-01', end='2025-08-01', amount=800_000_000)
        result = self.run_step()
        self.assertEqual(result['metrics']['drift'], 92_000_000)
        self.view.update(workspace='elsewhere')
        self.assertIsNone(self.run_step()['metrics']['drift'])

    def test_quiet_unknown_and_blocked(self):
        self.row.update(retries=None, requests=None, outcomes=None, pick=None, bridge=None,
                        quality=None)
        result = self.run_step()
        self.assertEqual(result['status'], 'quiet')
        self.assertIsNone(result['metrics']['retryBps'])
        with self.assertRaises(ValueError):
            self.run_step('start', result)
        self.row.update(reasons=['Critical failure'], owner=None)
        self.assertEqual(self.run_step()['owner'], 'Unassigned')
        self.assertEqual(self.run_step()['status'], 'open')

    def test_same_account_and_workflow_with_distinct_rows(self):
        started = self.run_step('start', self.run_step())
        self.run_step('resolve', started)
        self.row['id'] = 'second'
        self.assertEqual(self.run_step()['status'], 'open')
        self.run_step('start', self.run_step())
        self.row['id'] = 'first'
        self.assertEqual(self.run_step()['status'], 'resolved')

    def test_unrepresentable_bridge(self):
        self.row['bridge'] = dict(reference=2**53-1, volume=1)
        self.assertIsNone(self.run_step()['metrics']['volumeAdjusted'])
