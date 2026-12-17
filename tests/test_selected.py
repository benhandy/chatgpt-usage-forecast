"""Owner decisions must use the inspected portfolio's selected action."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evidence import review, selected
from opportunities.fixtures import demo
from opportunities.service import book


class SelectedReviews(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / 'owner.db'
        self.view = dict(book(demo(), '2025-07-01'), simulated=True)
        self.rows = {r['id']: r for r in self.view['rows']}
        self.row = self.rows['extract']
        self.small = dict(items=[self.item('triage', 'route'), self.item('extract', 'clean')])
        self.large = dict(items=[self.item('triage', 'route'), self.item('extract', 'both')])

    def item(self, name, action):
        choice = next(p for p in self.rows[name]['plans'] if p['action'] == action)
        return dict(choice, id=name)

    def call(self, plan, op='show', prior=None):
        return selected.investigate(self.db, self.view, self.row, plan, op,
                                    prior and prior['version'])

    def test_priced_choice_and_legacy_isolation(self):
        before = deepcopy(self.view)
        small = self.call(self.small)
        self.assertEqual(small['action'], 'clean')
        self.assertEqual(small['metrics']['planned'], 560000000)
        self.assertEqual(small['metrics']['fee'], 20000000)
        self.assertIsNone(small['metrics']['qualityDeltaBps'])
        large = self.call(self.large)
        self.assertEqual(large['metrics']['planned'], 475000000)
        self.assertEqual(large['metrics']['qualityDeltaBps'], -100)
        original = review.investigate(self.db, self.view, self.row)
        with self.assertRaises(ValueError):
            self.call(self.large, 'start', original)
        self.call(self.large, 'start', large)
        self.assertEqual(self.call(self.small), small)
        self.assertEqual(review.investigate(self.db, self.view, self.row), original)
        self.assertEqual(self.view, before)

    def test_plan_binding_and_adjacent_drift(self):
        small = self.call(self.small)
        changed = dict(items=[self.small['items'][1]])
        for other in (self.large, changed):
            with self.assertRaises(ValueError):
                self.call(other, 'start', small)
        started = self.call(self.small, 'start', small)
        self.assertEqual(self.call(self.small, 'resolve', started)['status'], 'resolved')
        self.row.update(start='2025-07-01', end='2025-08-01')
        next_metrics = self.call(self.small)['metrics']
        self.assertEqual(next_metrics['reviewedPlan'], 560000000)
        self.assertEqual(next_metrics['drift'], 160000000)
        self.assertIsNone(self.call(self.large)['metrics']['reviewedPlan'])

    def test_held_rows_keep_anomalies_without_promoting_an_unselected_action(self):
        for plan, action in [(dict(items=[]), 'hold'), (None, None)]:
            result = self.call(plan)
            self.assertEqual(result['action'], action)
            self.assertIn('Retries at least 5% of requests', result['signals'])
            self.assertNotIn('Review modeled opportunity', result['signals'])
            self.assertIsNone(result['metrics']['planned'])
            self.assertIsNone(result['metrics']['fee'])
        self.row = self.rows['contract']
        self.assertIn('Critical failure', self.call(self.small)['signals'])

    def test_mismatch_and_duplicate_rejection(self):
        altered = dict(self.small['items'][1], fee=0)
        with self.assertRaises(ValueError):
            self.call(dict(items=[altered]))
        with self.assertRaises(ValueError):
            self.call(dict(items=self.large['items'] * 2))
