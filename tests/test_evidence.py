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
