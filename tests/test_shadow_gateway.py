import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from shadow import approve, change, preview
from shadow.gateway import reserve, finish
from test_shadow import sample


class Gateway(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)/'local.db'
        self.start = int(datetime(2026, 1, 31, 23, tzinfo=timezone.utc).timestamp())
        self.rule = sample(action='both', duplicates=100, overlap=100, budget=100)
        self.scope = self.rule['scope']
        self.evidence = self.rule['evidence']
        quote = preview(self.db, self.rule, now=self.start)
        approve(self.db, self.rule, quote['token'], now=self.start)

    def event(self, key='a', amount=60, now=None, **flags):
        event = dict(id=key, amount=amount, scope=self.scope, protected=False,
                     routable=False, duplicate=False)
        event.update(flags)
        return reserve(self.db, self.scope, 1, self.evidence, event, now=now or self.start)

    def end(self, key, actual=None, **kwargs):
        return finish(self.db, self.scope, 1, self.evidence, key, actual, now=self.start, **kwargs)

    def test_concurrent_reservations_and_retries(self):
        with ThreadPoolExecutor(6) as pool:
            attempts = list(pool.map(self.event, ['a', 'b', 'a', 'b', 'a', 'b']))
        self.assertEqual(sorted(a['decision'] for a in attempts), ['allow']*3 + ['would-limit']*3)
        a = next(e for e in attempts if e['decision'] == 'allow')
        blocked = next(e for e in attempts if e['decision'] == 'would-limit')
        with self.assertRaises(ValueError):
            self.end(blocked['id'], 0)
        with self.assertRaises(ValueError):
            self.event(a['id'], amount=30)
        with self.assertRaises(ValueError):
            self.end(a['id'], 61)
        paid = self.end(a['id'], 20)
        self.assertEqual(self.end(a['id'], 20), paid)
        with self.assertRaises(ValueError):
            self.end(a['id'], 21)
        self.assertEqual(self.event('c')['decision'], 'would-warn')
        self.assertEqual(self.event('d', 20)['decision'], 'would-warn')
        self.assertEqual(self.event('e', 1)['decision'], 'would-limit')

    def test_protected_traffic_and_suppression(self):
        self.assertEqual(self.event(duplicate=True, routable=True)['decision'], 'would-suppress')
        self.assertEqual(self.event('b', 100, routable=True)['decision'], 'would-route')
        self.assertEqual(self.event('c', 1, protected=True, duplicate=True)['decision'], 'allow')
        self.assertEqual(self.event('d', 1, routable=True)['decision'], 'would-limit')

    def test_cancellation_and_lease_expiry(self):
        self.event()
        self.assertEqual(self.end('a')['status'], 'cancelled')
        self.assertEqual(self.event()['status'], 'cancelled')
        with self.assertRaises(ValueError):
            self.end('a', 0)
        self.assertEqual(self.event('b', 100)['status'], 'held')
        self.assertEqual(self.event('b', 100, now=self.start+300)['status'], 'expired')
        self.assertEqual(self.event('c', 100, now=self.start+300)['status'], 'held')

    def test_reset_preserves_event_identity_and_billed_month(self):
        self.event()
        self.end('a', 60)
        self.assertEqual(self.event(now=self.start+3600)['period'], '2026-01')
        new = self.event('b', now=self.start+3600)
        self.assertEqual((new['period'], new['status']), ('2026-02', 'held'))

    def test_reject_unknowns_changed_evidence_and_stale_actions(self):
        event = dict(id='x', amount=1, scope=self.scope, protected=False,
                     routable=True, duplicate=False)
        self.assertEqual(reserve(self.db, self.scope, 1, 'changed', event,
                                 now=self.start)['decision'], 'unsupported')
        self.assertEqual(self.event(scope='unknown')['decision'], 'unsupported')
        with self.assertRaises(ValueError):
            self.event(prompt='private')
        with self.assertRaises(ValueError):
            self.event(amount=True)
        self.event()
        change(self.db, self.scope, 1, 'pause', now=self.start)
        with self.assertRaises(ValueError):
            self.end('a', 20)
        self.assertEqual(self.event('b')['decision'], 'unsupported')
