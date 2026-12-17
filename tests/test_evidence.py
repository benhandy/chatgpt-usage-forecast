"""Operator evidence must stay aggregate, redacted and arithmetically exact."""
import unittest

from evidence.ingest import loads, normalize, outcomes


def document(*rows, **extra):
    basic = dict(id='triage', account='a1', product='API', provider='OpenAI',
                 amount='0.000805', requests=4, outcomes=3, team='Support',
                 workflow='Review tickets', actor_type='service', actor='svc-12')
    return dict(schema='spend-1', workspace='w1', source='gateway', revision=1,
                start='2025-06-01', end='2025-07-01', recorded='2025-07-02T00:00:00Z',
                currency='USD', rows=[dict(basic, **r) for r in rows or ({},)], **extra)


class Metadata(unittest.TestCase):
    def test_exact_and_unknown(self):
        result = normalize(document({}, dict(id='second', amount='0.0002', team=None,
                                             workflow=None), statement='0.001006'))
        self.assertEqual(result['totals']['amount'], '0.001005')
        self.assertEqual(result['totals']['statement_delta'], '0.000001')
        self.assertEqual(result['totals']['unallocated'], '0.0002')
        self.assertEqual(result['rows'][0]['attribution'], 'direct')
        self.assertEqual(result['rows'][1]['attribution'], 'unassigned')
        self.assertIsNone(result['rows'][1]['cached'])
        self.assertEqual(normalize(document(dict(outcomes=0)))['rows'][0]['outcomes'], 0)

    def test_invalid_or_sensitive(self):
        cases = [dict(amount=0.12), dict(amount='-0.34'), dict(requests=True),
                 dict(workflow='=formula'), dict(actor='someone@example.org'),
                 dict(actor='sk-123456789'), dict(owner='sk-test'), dict(actor_type='person'),
                 dict(actor=None), dict(prompt='content'), dict(credential='abc'),
                 dict(start='2025-05-31'), dict(outcomes=5), dict(units=400),
                 dict(eligible=4, protected=1), dict(duplicates=2, eligible=1, overlap=2)]
        for row in cases:
            with self.subTest(fields=row.keys()), self.assertRaises(ValueError) as error:
                normalize(document(row))
            self.assertNotIn('someone@example.org', str(error.exception))
        for key, value in [('revision', 0), ('currency', None), ('schema', 'unknown'),
                           ('recorded', '2025-06-30T23:59:59Z'), ('end', '2025-02-30')]:
            with self.assertRaises(ValueError):
                normalize(dict(document(), **{key: value}))
        with self.assertRaises(ValueError):
            normalize(document({}, {}))

    def test_strict_json_and_outcomes(self):
        for raw in ['{"a":1,"a":2}', '[NaN]', '{bad']:
            with self.assertRaises(ValueError):
                loads(raw)
        self.assertEqual(outcomes([('job-1', False), ('job-1', True), ('job-1', True),
                                   ('job-2', False), ('job-3', True)]), 2)


class Allocation(unittest.TestCase):
    def setUp(self):
        self.row = dict(team=None, workflow=None, actor=None, actor_type='unknown',
                        project='shared', amount='1.000000000001')
        self.scope = dict(start='2025-05-01', end='2025-09-01', account='a1',
                          product='API', provider='OpenAI', project='shared')

    def test_mapping_dates_and_partial_coverage(self):
        rule = dict(self.scope, team='Ops', workflow='Triage', owner='admin')
        result = normalize(document(self.row, mappings=[rule]))
        self.assertEqual(result['rows'][0]['attribution'], 'mapped')
        self.assertEqual(result['rows'][0]['owner'], 'admin')
        self.assertIsNone(result['rows'][0]['actor'])
        later = normalize(document(dict(self.row, start='2025-06-02'),
                                   mappings=[dict(rule, start='2025-07-01')]))
        self.assertEqual(later['rows'][0]['attribution'], 'unassigned')
        self.assertEqual(later['coverage'], dict(days=30, represented=29))
        for maps in [[rule, rule], [dict(rule, start='2025-06-02')], [dict(rule, prompt='bad')]]:
            with self.assertRaises(ValueError):
                normalize(document(self.row, mappings=maps))

    def test_allocation_is_exact_without_splitting_usage(self):
        shares = dict(self.scope, basis_points={'A': 2500, 'B': 2500})
        result = normalize(document(self.row, mappings=[shares]))
        self.assertEqual(len(result['rows']), 1)
        self.assertEqual(result['rows'][0]['requests'], 4)
        self.assertEqual(result['rows'][0]['attribution'], 'allocated')
        self.assertEqual(result['rows'][0]['allocation'], {'A': '0.25', 'B': '0.25'})
        self.assertEqual(result['totals']['unallocated'], '0.500000000001')
        full = dict(shares, basis_points={'A': 5000, 'B': 5000})
        result = normalize(document(self.row, mappings=[full]))
        self.assertEqual(result['rows'][0]['allocation']['A'], '0.500000000001')
        self.assertEqual(result['totals']['unallocated'], '0')
        with self.assertRaises(ValueError):
            normalize(document(self.row, mappings=[dict(shares, basis_points={'A': 10001})]))


class Revisions(unittest.TestCase):
    def test_snapshot_integrity_and_conflict(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from evidence.store import latest, publish
        with TemporaryDirectory() as folder:
            path = Path(folder)/'evidence.db'
            first = document()
            self.assertEqual(publish(path, first), publish(path, first))
            self.assertIsNone(latest(path, 'another', 'gateway'))
            with self.assertRaises(ValueError):
                publish(path, document(dict(amount='1')))
            for bad in [document(dict(prompt='secret')), document(dict(amount='broken'))]:
                with self.assertRaises(ValueError):
                    publish(path, dict(bad, revision=2))
            self.assertEqual(latest(path, 'w1', 'gateway'), normalize(first))
            next_view = publish(path, dict(document(dict(amount='2')), revision=2))
            with self.assertRaises(ValueError):
                publish(path, first)
            self.assertEqual(latest(path, 'w1', 'gateway'), next_view)
            self.assertEqual(latest(path, 'w1', 'gateway', revision=1), normalize(first))

    def test_concurrent_conflict(self):
        from concurrent.futures import ThreadPoolExecutor
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from evidence.store import publish
        with TemporaryDirectory() as folder:
            path = Path(folder)/'evidence.db'
            def save(n):
                try:
                    publish(path, document(dict(amount=str(n))))
                    return True
                except ValueError:
                    return False
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sum(pool.map(save, [1, 2])), 1)


class Commands(unittest.TestCase):
    def test_templates_and_private_export(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import subprocess
        import sys
        with TemporaryDirectory() as folder:
            path = Path(folder)/'input.json'
            cli = [sys.executable, '-m', 'evidence']
            for kind in ('workflow', 'openai', 'claude'):
                example = subprocess.check_output(cli+['--template', kind])
                path.write_bytes(example)
                dest = Path(folder)/(kind+'.json')
                args = cli+[str(path), '--export', str(dest), '--database', str(dest)+'.sqlite']
                info = subprocess.check_output(args)
                view = normalize(loads(dest.read_text()))
                self.assertEqual(loads(info)['totals'], view['totals'])
                self.assertNotIn(b'actor', info)
                self.assertNotEqual(subprocess.run(args, capture_output=True).returncode, 0)
            path.write_text('{"api_key": "mustNeverPrintThis"}')
            result = subprocess.run(cli+[str(path)], capture_output=True)
            self.assertNotIn(b'mustNeverPrintThis', result.stderr + result.stdout)
            self.assertEqual(result.returncode, 2)


class PrivacyAndCounts(unittest.TestCase):
    def test_nested_tokens_and_impossible_quantities(self):
        for change in (dict(actor='svc-sk-proj-synthetic'),
                       dict(workflow='Owner sk-proj-synthetic'), dict(cached=888),
                       dict(uncached=2), dict(failures=4), dict(outcomes=4, retries=1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                normalize(document(change))
