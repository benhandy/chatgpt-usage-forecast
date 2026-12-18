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

    def test_incomplete_critical_pair_is_unknown(self):
        row = dict(self.checks[0], baselinepass='unknown')
        public, candidate = assess(dict(quality=[row]))
        self.assertIsNone(candidate)
        self.assertIn('0 valid pairs', str(public))
        self.assertIn('critical failure status unknown', public['summary'])
        self.assertNotIn('0 new failures', str(public))
        self.assertIn('1 incomplete check', str(public))

    def test_partial_scope_is_distinct_from_conflict(self):
        traffic = dict(self.traffic, project=self.deployment['project'])
        for correction, note in [({}, 'shared scope'), ({'deploymentid':'other'}, 'IDs differ'),
                                 ({'project':'other'}, 'Projects differ')]:
            public, doc = assess(dict(deployment=[self.deployment], routing=[dict(traffic, **correction)]))
            self.assertIsNone(doc)
            self.assertIn('51%', public['summary'])
            self.assertIn(note, public['detail'])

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


class ApprovalTest(TestCase):
    @classmethod
    def setUpClass(cls):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from evidence.board_examples import generate
        from operations import utc
        from opportunities import service
        from shadow.archived import load

        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name)/'files'
        generate(cls.root)
        cls.path = cls.root/'private/forecast/imports.sqlite3'
        src = cls.root/'original.json'
        cls.original = service.source(src)
        cls.view = service.snapshot(src.read_bytes(), utc().date().isoformat(), False)
        cls.saved = load(cls.path, cls.view)

    def tables(self, case='match'):
        from evidence.tables import read
        from evidence.charges import key

        tables = {}
        for file in sorted((self.root/case).iterdir()):
            data = file.read_bytes()
            self.assertNotIn(self.saved['digest'].encode(), data)
            rows = read(data)[0][1]
            headers = [key(k) for k in rows[0][1]]
            kind = role(headers) or 'invoice'
            tables[kind] = [dict(zip(headers, cells)) for _, cells in rows[1:]]
        self.assertEqual(tables['invoice'].pop()['type'], 'Total')
        return tables

    def review(self, tables, *, reconciled=True, goal=None):
        from opportunities.service import dispatch

        public, doc = assess(tables, self.original, self.saved, reconciled=reconciled)
        self.assertNotIn(self.saved['digest'], str(public))
        self.assertNotIn('triage', str(public))
        if doc is None:
            return public, None, None
        request = dict(op='archived-follow', scenario='upload', raw=json.dumps(doc),
                       snapshot=[self.view['fingerprint'], self.view['current']],
                       digest=self.saved['digest'])
        if goal is not None:
            request['next'] = goal
        bill = dispatch(self.path, request, self.view, original=self.original)
        self.assertIsNone(bill['verifiedSavings'])
        return public, bill, bill['outcome']['records'][0]

    def test_cold_start_no_retrospective_authority(self):
        from evidence.ordinary import review
        cases = self.root/'match'
        files = [(cases/f).read_bytes() for f in ('usage.tsv', 'invoice.csv', 'deployment.csv')]
        for order in (files, files[::-1]):
            result, candidate = review(order)
            self.assertIsNone(candidate)
            self.assertEqual(result['total'], '7637.44')
            self.assertIn('10,000 requests', result['operation']['detail'])
            self.assertIn('$797.44 service', result['operation']['detail'])
            self.assertIn('routing counts', result['operation']['next'])
        changed = [*files[:-1], files[-1].replace(b'OpenAI', b'Other')]
        result, candidate = review(changed)
        self.assertIsNone(candidate)
        self.assertIn('No unique service line', result['operation']['detail'])
        self.assertEqual(result['total'], '7637.44')

    def test_exact_reconstruction_and_verdict(self):
        from evidence.outcome_examples import invoice

        verdicts = {'match':'hold', 'partial':'pause', 'latency':'pause', 'ended':'review',
                    'critical':'rollback', 'critical-dispute':'rollback', 'demand':'review'}
        for case, expected in verdicts.items():
            with self.subTest(case=case):
                tables = self.tables(case)
                _, doc = assess(tables, self.original, self.saved, reconciled=True)
                reference = invoice(case, self.saved['digest'])
                self.assertEqual(doc, reference)
                _, bill, record = self.review(dict(reversed(list(tables.items()))))
                self.assertEqual(record['verdict'], expected)
                if case == 'match':
                    self.assertEqual((bill['service'], bill['setup'], bill['actual']),
                                     (797440000, 100000000, 897440000))
                    self.assertEqual((record['estimated'], record['quality']['count']), (302560000, 600))
                if case == 'partial':
                    self.assertEqual((bill['actual'], bill['variance'], bill['outcome']['workspaceVariance']),
                                     (998080000, 100640000, 98080000))
                if case == 'demand':
                    self.assertEqual(bill['rows'][0]['volumeAdjusted'], 600000000)
                    self.assertIsNone(record['estimated'])

    def test_goal_is_read_only(self):
        tables = self.tables()
        before = self.path.read_bytes()
        for slow, expected in ((True, 78), (False, 75)):
            goal = dict(goal='budget', budget=7500000000, slow=slow)
            _, _, record = self.review(tables, goal=goal)
            self.assertEqual(record['verdict'], 'expand')
            f = record['future']
            self.assertEqual(f['percent'], expected)
            if not slow:
                self.assertEqual((f['extra'], f['bill'], f['benefit']), (560, 7496000000, 41440000))
        self.assertEqual(self.review(tables)[2]['verdict'], 'hold')
        self.assertEqual(self.path.read_bytes(), before)

    def test_dispute_withholds_economics_and_retains_critical(self):
        for reconciled in (None, False):
            _, b, r = self.review(self.tables(), reconciled=reconciled)
            self.assertIsNone(b['variance'])
            self.assertIsNone(r['estimated'])
            self.assertIsNone(r['future'])
            public, _, r = self.review(self.tables('critical'), reconciled=reconciled)
            self.assertTrue(public['critical'])
            self.assertEqual(r['verdict'], 'rollback')

    def test_no_live_advice_for_unrelated_or_malformed_evidence(self):
        tables = self.tables('critical')
        for key, column, change in [
                ('invoice', 'provider', 'Unknown'), ('invoice', 'account', 'another'),
                ('usage', 'owner', 'new'), ('usage', 'periodendexclusive', '2026-01-01'),
                ('deployment', 'status', 'Rolled back'), ('deployment', 'effectiveat', '2026-12-01'),
                ('routing', 'eligible', '7999'), ('routing', 'project', 'other'),
                ('quality', 'deploymentid', 'other'), ('quality', 'caseid', 'post-1')]:
            with self.subTest(column=column):
                modified = [dict(tables[key][0], **{column:change}), *tables[key][1:]]
                public, _, r = self.review({**tables, key:modified})
                self.assertTrue(public['critical'])
                if r:
                    self.assertEqual(r['verdict'], 'review')
        self.assertIsNone(assess(tables, self.original)[1])
        for key in ('deployment', 'routing', 'usage'):
            _, _, r = self.review({**tables, key:tables[key] * 2})
            self.assertTrue(not r or r['verdict'] == 'review')

    def test_extra_scope_and_time_columns_cannot_override_the_service_record(self):
        tables = self.tables()
        goal = dict(goal='budget', budget=7500000000, slow=False)
        for role, key, value in [
                ('invoice', 'workspace', 'other'), ('invoice', 'servicedate', '2021-01-01'),
                ('invoice', 'serviceend', '2021-01-01'), ('usage', 'projectid', 'other'),
                ('deployment', 'modelid', 'other'), ('deployment', 'currency', 'EUR'),
                ('routing', 'accountid', 'other'), ('routing', 'vendor', 'other'),
                ('quality', 'workspace', 'other'), ('quality', 'workflowid', 'other'),
                ('quality', 'billingcurrency', 'EUR'), ('quality', 'serviceperiodend', '2021-01-01')]:
            with self.subTest(role=role, column=key):
                altered = [dict(tables[role][0], **{key:value}), *tables[role][1:]]
                _, _, r = self.review({**tables, role:altered}, goal=goal)
                if r:
                    self.assertIsNone(r['estimated'])
                    self.assertIsNone(r['future'])
        service = tables['usage'][0]
        tables['deployment'][0].update(workspace=service['workspace'], projectid=service['project'])
        tables['routing'][0].update(accountid=service['account'], currency=service['currency'])
        self.assertEqual(self.review(tables, goal=goal)[2]['verdict'], 'expand')

    def test_no_rounding_fractional_measured_exposure(self):
        tables = self.tables()
        tables['routing'][0]['switched'] = '5441'
        public, _, record = self.review(tables)
        self.assertNotIn('%', public['summary'])
        self.assertIn('5,441', public['summary'])
        self.assertEqual(record['verdict'], 'review')
        self.assertIsNone(record['estimated'])

    def test_incomplete_inputs_remain_uncertain(self):
        tables = self.tables()
        for key, column in [('usage', 'requests'), ('usage', 'protected'), ('invoice', 'lineid'),
                            ('deployment', 'active'), ('routing', 'termsconfirmed'),
                            ('routing', 'returns'), ('quality', 'fresh'), ('quality', 'fallbackms')]:
            with self.subTest(key=key, column=column):
                first = dict(tables[key][0])
                del first[column]
                _, _, r = self.review({**tables, key:[first, *tables[key][1:]]})
                if r:
                    self.assertIsNone(r['estimated'])
                    self.assertIsNone(r['future'])
        _, _, r = self.review({**tables, 'quality':[]})
        self.assertEqual(r['verdict'], 'pause')
        self.assertIsNone(r['estimated'])
