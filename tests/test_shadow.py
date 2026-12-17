import unittest

from shadow.policy import decision, replay, validate


def sample(**overrides):
    return dict(dict(scope='demo/triage/atlas', evidence='fixture-v1', owner='Support',
                     action='route', model='Atlas', candidate='Swift',
                     calls=10_000, protected=2_000, routable=8_000, fallbacks=400,
                     before=1_200_000_000, after=608_000_000, fee=100_000_000), **overrides)


class ReplayTests(unittest.TestCase):
    def test_lower_price_with_fallback_and_protected_cohort(self):
        spec = validate(sample())
        summary = replay(spec)
        self.assertEqual(summary['decisions'], {'allow': 2000, 'would-route': 8000})
        self.assertEqual(summary['fallbacks'], 400)
        self.assertEqual(summary['attempts'], 10400)
        self.assertEqual(summary['net'], 492_000_000)
        self.assertEqual(summary['protected'], 2000)

    def test_skip_overlapping_routed_calls_once(self):
        spec = validate(sample(action='both', duplicates=500, overlap=500))
        summary = replay(spec)
        self.assertEqual(summary['routed'], 7500)
        self.assertEqual(summary['skipped'], 500)
        self.assertEqual(summary['attempts'], 9900)
        self.assertEqual(sum(summary['decisions'].values()), 10000)
        clean = validate(sample(action='clean', candidate='', duplicates=300,
                                fallbacks=0, routable=0))
        self.assertEqual(replay(clean)['decisions'], {'allow': 9700, 'would-suppress': 300})

    def test_only_allowlisted_identifiers_and_consistent_counts(self):
        for changes in (dict(scope='person@example.com'), dict(owner='<script>'),
                        dict(prompt='discard'), dict(calls=True), dict(duplicates=-1),
                        dict(owner='Bearer example'), dict(scope='sk-example'),
                        dict(model='example sk-test'), dict(scope='test/ghp_example'),
                        dict(candidate='team/xoxb-example'),
                        dict(calls=9999), dict(overlap=1), dict(fallbacks=8001),
                        dict(before=2**53), dict(after=2**53-1), dict(fee=700_000_000),
                        dict(candidate='Atlas'), dict(action='seat'), dict(budget=0)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate(sample(**changes))

    def test_guard_priority(self):
        spec = validate(sample(action='both', duplicates=300, overlap=300, budget=1000))
        self.assertEqual(decision(spec, protected=True, duplicate=True, reserved=2000), 'allow')
        self.assertEqual(decision(spec, duplicate=True, routable=True), 'would-suppress')
        self.assertEqual(decision(spec, routable=True, reserved=1001), 'would-limit')
        self.assertEqual(decision(spec, reserved=800), 'would-warn')
        self.assertEqual(decision(spec, reserved=1000, routable=True), 'would-route')
