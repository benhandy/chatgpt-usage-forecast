"""Follow-up decisions must use the selected action and the full invoiced cost."""
from datetime import datetime, timezone
import json
import unittest
from unittest.mock import patch

from evidence.follow import compare, example
from opportunities.fixtures import demo
from opportunities.service import book


class Follow(unittest.TestCase):
    def setUp(self):
        self.view = dict(book(demo(), '2025-07-01'), simulated=True)
        self.rows = {r['id']: r for r in self.view['rows']}
        self.plan = {'items': [self.pick('triage', 'route'), self.pick('extract', 'clean')]}

    def pick(self, key, action):
        return dict(next(p for p in self.rows[key]['plans'] if p['action'] == action), id=key)

    def test_follow_selected_only_no_fabricated_implementation(self):
        report = compare(self.view, self.plan, 'matched')
        self.assertEqual(report['planned'], 1_268_000_000)
        self.assertEqual(report['actual'], 1_920_000_000)
        self.assertEqual(report['variance'], 652_000_000)
        self.assertEqual(report['status'], 'matched')
        triage, extraction = report['rows']
        self.assertEqual(triage['variance'], 492_000_000)
        self.assertEqual(triage['planned'], 708_000_000)
        self.assertEqual(triage['implementation'], 'unknown')
        self.assertEqual(extraction['action'], 'clean')
        self.assertEqual(extraction['planned'], 560_000_000)
        self.assertIsNone(report['verifiedSavings'])
        self.assertNotIn('svc-inbox', json.dumps(report))

    def test_lower_demand_is_not_a_saving(self):
        report = compare(self.view, self.plan, 'demand')
        triage = report['rows'][0]
        self.assertEqual(triage['actual'], 600_000_000)
        self.assertEqual(triage['volumeAdjusted'], 600_000_000)
        self.assertEqual(triage['requests'], 5000)
        self.assertIsNone(triage['variance'])
        self.assertIsNone(report['variance'])

    def test_suppression_of_incomparable_rows(self):
        for fixture in ('owner', 'disputed', 'stale'):
            with self.subTest(fixture=fixture):
                report = compare(self.view, self.plan, fixture)
                self.assertIsNone(report['rows'][0]['variance'])
                self.assertIsNone(report['variance'])
                self.assertTrue(report['reasons'])
        self.assertEqual(compare(self.view, self.plan, 'disputed')['residual'], 10_000_000)
        self.assertEqual(compare(self.view, self.plan, 'owner')['status'], 'partial')
        self.assertEqual(compare(self.view, self.plan, 'stale')['status'], 'unresolved')
        self.assertEqual(compare(self.view, self.plan, 'matched')['status'], 'matched')

    def test_no_synthetic_follow_up_of_private_input(self):
        with self.assertRaises(ValueError):
            compare(dict(self.view, simulated=False), self.plan, 'matched')
        with self.assertRaises(ValueError):
            compare(self.view, self.plan, 'matched', '{}')
        self.assertEqual(compare(self.view, {'items': []}, 'matched')['status'], 'unresolved')

    def upload(self, obj):
        with patch('evidence.follow.utc', return_value=datetime(2025,8,2,tzinfo=timezone.utc)):
            return compare(self.view, self.plan, 'upload', json.dumps(obj))

    def test_custom_line_amounts_and_documentation(self):
        data = example()
        data['lines'] += [
            dict(row='triage', id='s', kind='setup', amount='100'),
            dict(row='triage', id='c', kind='credit', amount='-2.000001'),
            dict(row='triage', id='a', kind='adjustment', amount='0.001')]
        data['implemented'] = [dict(row='triage', action='route', reference='log-1')]
        report = self.upload(data)
        self.assertEqual(report['setup'], 100_000_000)
        self.assertEqual(report['credit'], -2_000_001)
        self.assertEqual(report['adjustment'], 1000)
        self.assertEqual(report['rows'][0]['actual'], 1_298_000_999)
        self.assertEqual(report['rows'][0]['implementation'], 'documented')
        self.assertNotIn('log-1', json.dumps(report))
        self.assertIsNone(report['verifiedSavings'])

    def test_duplicates_missing_lines_and_scope(self):
        data = example()
        first = data['lines'][0]
        data['lines'].append(first.copy())
        self.assertEqual(self.upload(data)['actual'], 1_920_000_000)
        data['lines'][-1]['amount'] = '1'
        with self.assertRaises(ValueError):
            self.upload(data)
        for changes in (dict(source='unrelated'), dict(currency='EUR'), dict(revision=1),
                        dict(start='2025-07-02')):
            data = example()
            data['evidence'].update(changes)
            with self.assertRaises(ValueError):
                self.upload(data)
        data = example()
        data['evidence']['statement'] = '12'
        self.assertIsNone(self.upload(data)['variance'])
        data = example()
        data['lines'] = []
        self.assertIsNone(self.upload(data)['actual'])

    def test_reject_bad_sign_precision_and_unsupported_fields(self):
        for changes in (dict(amount='-1'), dict(amount='1.0000001'),
                        dict(amount='1', kind='credit'), dict(note='private-marker'),
                        dict(kind='private-marker'), dict(row='private-marker')):
            data = example()
            data['lines'][0].update(changes)
            with self.assertRaises(ValueError) as error:
                self.upload(data)
            self.assertNotIn('private-marker', str(error.exception))

    def test_actor_alias_and_outcome_mismatch(self):
        data = example()
        r = data['evidence']['rows'][0]
        r.update(actor='p-173', actor_type='person')
        report = self.upload(data)
        self.assertNotIn('p-173', json.dumps(report))
        r['outcomes'] -= 1
        self.assertIsNone(self.upload(data)['variance'])

    def test_adjacent_fictional_short_windows_use_import_rules(self):
        from evidence.follow import pair
        today = datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc)
        with patch('evidence.follow.utc', return_value=today):
            base, later = pair()
            view = dict(book(base, '2026-01-02'), simulated=False)
            self.assertEqual(view['benefit'], 861_000_000)
            self.assertEqual(view['start'], '2025-12-27')
            result = compare(view, self.plan, 'upload', json.dumps(later))
            self.assertTrue(result['simulated'])
            self.assertEqual(result['variance'], 652_000_000)
            later['evidence']['recorded'] = '2026-01-02T00:00:01Z'
            with self.assertRaises(ValueError):
                compare(view, self.plan, 'upload', json.dumps(later))

    def test_partial_missing_and_removed_owner(self):
        for edit in (dict(owner=None), dict(end='2025-07-31'), dict(account='other')):
            data = example()
            data['evidence']['rows'][0].update(edit)
            report = self.upload(data)
            self.assertEqual(report['status'], 'partial')
            self.assertIsNone(report['variance'])

    def test_implementation_evidence_must_match_selected_action(self):
        data = example()
        data['implemented'] = [dict(row='extract',action='both',reference='ops-7')]
        other = self.upload(data)['rows'][1]
        self.assertEqual(other['implementation'], 'unknown')
        self.assertIn('Different action documented', other['reasons'])
        self.assertIsNone(other['variance'])
        data['simulated'] = False
        with self.assertRaises(ValueError):
            self.upload(data)
