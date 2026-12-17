import json
import unittest
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from fractions import Fraction as F
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import dashboard
import intelligence
import operations
import workspace_api
from forecast import DAY, EXAMPLES
from ledger import read_ledger, reconcile


DEMO = Namespace(demo=True, api=False, as_of=None, every=None)


class OperationsTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)/"audit.sqlite3"
        self.work = dashboard.load(DEMO)
        self.budgets = dashboard.budgets(DEMO)

    def sync(self, work=None):
        return operations.sync(self.db, lambda: work or self.work,
                               lambda w, db: dashboard.publish(w, db, DEMO))

    def read(self, key):
        with operations.transaction(self.db) as db:
            return operations.get(db, key)

    def test_revision_keeps_one_preview_per_owner(self):
        _, result, first = self.sync()
        self.assertEqual(len(self.read('outbox')), 2)
        self.assertEqual(first['revisions'], 0)
        self.assertIn('Engineering', self.read(result['weeklyKey']))
        self.assertEqual(result['week']['spikes'], ['2025-04-14'])
        self.assertIn(['2025-04-14', 'Engineering', '110', '355', '245'], result['week']['detail'])
        revised = replace(self.work, values=[F(251)]+self.work.values[1:], teams=None)
        _, _, second = self.sync(revised)
        self.assertEqual(second['revisions'], 1)
        self.assertEqual(self.read('outbox'), {})

    def test_concurrent_refresh_serializes_and_deduplicates(self):
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: self.sync(), range(8)))
        self.assertEqual(len(self.read('outbox')), 2)
        self.assertEqual(len({r[1]['weeklyKey'] for r in results}), 1)
        self.assertEqual(self.read('snapshot')['values'][-1], '590')

    def test_rollback_and_stale_suppression(self):
        _, result, ok = self.sync()
        def fail(w, db):
            operations.put(db, 'outbox', {'danger': 'bad'})
            raise ValueError('Incomplete data')
        with self.assertRaises(ValueError):
            operations.sync(self.db, lambda: self.work, fail)
        self.assertEqual(self.read('status')['success'], ok['success'])
        self.assertEqual(self.read('status')['error'], 'Incomplete data')
        self.assertNotIn('danger', self.read('outbox'))
        server = object.__new__(dashboard.Dashboard)
        server.args, server.work, server.db_path, server.loaded = DEMO, self.work, self.db, ok['success']
        self.assertFalse(server.current())
        self.assertEqual(self.sync()[2]['error'], None)

    def test_rollover_or_changed_terms(self):
        self.sync()
        revised = replace(self.work, plan=replace(self.work.plan, allowance=F(14000)))
        self.assertTrue(self.sync(revised)[2]['rollover'])

    def test_stale_utc_cutoff(self):
        server = object.__new__(dashboard.Dashboard)
        server.work = self.work
        server.args = Namespace(demo=False, as_of=None)
        with patch('dashboard.utc') as now:
            now.return_value.date.return_value = self.work.cutoff+DAY
            self.assertFalse(server.current())

    def test_retry_backoff_and_long_delay(self):
        transient = workspace_api.TransientError('rate limited', 4)
        with patch('workspace_api.time.sleep') as sleep, patch('workspace_api.get_page',
                side_effect=[transient, {'data': []}]):
            self.assertEqual(workspace_api.retry_page(None), {'data': []})
            sleep.assert_called_once_with(4)
        for exc, attempts in [(ValueError('HTTP 403'), 1),
                              (workspace_api.TransientError('wait', 120), 1),
                              (workspace_api.TransientError('busy'), 3)]:
            with patch('workspace_api.get_page', side_effect=exc) as fetch, patch('workspace_api.time.sleep'):
                with self.assertRaises(ValueError):
                    workspace_api.retry_page(None)
                self.assertEqual(fetch.call_count, attempts)

    def test_schedule_and_dry_run(self):
        args = Namespace(**(vars(DEMO) | {'every': 60}))
        with patch('dashboard.refresh_source', return_value=(None, {'weeklyKey':'x'}, {})), \
                patch('dashboard.time.sleep', side_effect=KeyboardInterrupt) as sleep, patch('builtins.print'):
            with self.assertRaises(KeyboardInterrupt):
                dashboard.scheduled(args)
            sleep.assert_called_once_with(3600)
        with patch('sys.argv', ['dashboard.py', '--demo', '--dry-run', '--every', '30']), \
                patch('dashboard.refresh_source') as refresh, patch('builtins.print'):
            self.assertEqual(dashboard.main(), 0)
            refresh.assert_not_called()

    def test_seasonality_and_zero_history(self):
        w = intelligence.weekly
        self.assertFalse(w([F(1)]*10, self.work.cutoff)['rows'])
        self.assertIn('prior week zero', w([F(0)]*7+[F(90)]*7, self.work.cutoff)['note'])
        regular = list(map(F, [100, 200, 100, 200, 120, 0, 0]))*6
        self.assertEqual(w(regular, self.work.cutoff)['spikes'], [])
        regular[-1] = F(100)
        self.assertEqual(w(regular, self.work.cutoff)['spikes'], [str(self.work.cutoff-DAY)])

    def test_routing_and_persistence(self):
        _, data, _ = self.sync()
        self.assertEqual(data['unassigned'], '770')
        self.assertEqual(data['unallocated'], '210')
        issue = next(a for a in data['alerts'] if a['team'] == 'Engineering')
        self.assertNotIn('Product', issue['preview'])
        self.assertNotIn('Sam Ellis', issue['preview'])
        for state in ['Acknowledged', 'Snoozed', 'Resolved', 'Open']:
            with operations.transaction(self.db) as db:
                intelligence.transition(self.work, db, self.budgets, issue['id'], state)
            self.sync()
            self.assertEqual(len(self.read('outbox')), 2 if state == 'Open' else 1)
        with self.assertRaises(ValueError), operations.transaction(self.db) as db:
            intelligence.transition(self.work, db, self.budgets, 'unknown', 'Open')

    def test_snooze_expires_with_data(self):
        issue = self.sync()[1]['alerts'][0]
        with operations.transaction(self.db) as db:
            intelligence.transition(self.work, db, self.budgets, issue['id'], 'Snoozed')
        self.assertNotIn(issue['id'], self.read('outbox'))
        self.sync(dashboard.load(DEMO, True))
        self.assertIn(issue['id'], self.read('outbox'))

    def test_brief_person_and_invalid_date(self):
        week = intelligence.weekly(self.work.values, self.work.cutoff)
        report = intelligence.weekly_report(self.work, week, {'target':'360','wait':5}, '<bad>')
        self.assertNotIn('<bad>', report)
        self.assertIn('$9.60', report)
        with self.assertRaises(ValueError):
            intelligence.weekly_report(self.work, week, review='2025-04-01')

    def test_day_delay_and_crossing_boundary(self):
        first = self.work.evaluate({})
        self.assertEqual((first['marginal'], first['drop'], first['nextSafe']), ('7.20','8','392'))
        last = self.work.evaluate({'target':'360','wait':4})
        self.assertEqual(str(last['impossibleFrom']), '2025-04-20')
        self.assertEqual(last['marginal'], '9.60')
        self.assertEqual(self.work.evaluate({'wait':15})['nextSafe'], '')


class StatementTests(unittest.TestCase):
    def setUp(self):
        self.path = EXAMPLES/'statement.json'
        self.data = json.loads(self.path.read_text(encoding='utf-8'))

    def test_four_imports_and_units(self):
        result = read_ledger(self.path)
        costs = {r[0]:r[5] for r in result['rows'] if r[5] != '—'}
        self.assertEqual(costs, {'OpenAI API':'48.25', 'Gemini':'17.65', 'Cursor':'16.75', 'Anthropic':'34.20'})
        self.assertEqual(result['totals'], [['USD','149.85']])
        self.assertTrue(any(r[-2:] == ['8.00','Mismatch'] for r in result['rows']))
        self.assertTrue(any(r[-1] == 'Unmatched charge' for r in result['rows']))
        self.assertEqual(result['verified'], [])

    def test_repeat_import_and_duplicate_lines(self):
        result = reconcile(self.data)
        self.assertEqual(result, reconcile(self.data))
        self.data['invoices'] *= 2
        self.assertEqual(reconcile(self.data)['totals'], result['totals'])

    def test_duplicate_provider_period_or_conflicting_id(self):
        self.data['sources'].append(self.data['sources'][0])
        with self.assertRaisesRegex(ValueError,'Overlapping'):
            reconcile(self.data)
        self.data['sources'].pop()
        self.data['invoices'][4]['amount']='998'
        with self.assertRaisesRegex(ValueError,'Conflicting'):
            reconcile(self.data)

    def test_incomplete_and_mixed_currency(self):
        for i in range(4):
            with self.subTest(i=i):
                data = json.loads(self.path.read_text(encoding='utf-8'))
                source = data['sources'][i]['data']
                if i < 2:
                    source['has_more'] = True
                elif i == 2:
                    source[0]['currency'] = 'GBP'
                else:
                    source['pagination']['hasNextPage'] = True
                with self.assertRaises(ValueError):
                    reconcile(data)

    def test_requires_matched_comparable_and_reviewed_evidence(self):
        ev = self.data['invoices'][0] | dict(baseline='60', comparable=True, approved=False,
               basis='Equal volume and period', baseline_reference='before', evidence_reference='after',
               reviewer='A Reviewer')
        self.data['evidence'] = [ev]
        self.assertEqual(reconcile(self.data)['verified'], [])
        ev['approved'] = True
        self.assertEqual(reconcile(self.data)['verified'][0][3], '11.75')
        self.data['evidence'] = [ev | self.data['invoices'][3]]
        self.assertEqual(reconcile(self.data)['verified'], [])

    def test_subcent_discrepancy_and_nonmidnight_bucket(self):
        self.data['sources'][0]['data']['data'][0]['results'][0]['amount']['value'] = '48.251'
        record = next(r for r in reconcile(self.data)['rows'] if r[0] == 'OpenAI API')
        self.assertEqual(record[-2:], ['-0.001', 'Mismatch'])
        self.data['sources'][0]['data']['data'][0]['start_time'] += 1
        with self.assertRaises(ValueError):
            reconcile(self.data)
