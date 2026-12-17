import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from shadow import approve, change, preview, state
from test_shadow import sample


class Receipts(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)/'rules.db'
        self.scope = sample()['scope']
        self.rule = sample()

    def test_parallel_clicks_only_one_record(self):
        quote = preview(self.db, self.rule)
        self.assertEqual(state(self.db, self.scope)['status'], 'none')
        with ThreadPoolExecutor(4) as pool:
            clicks = list(pool.map(lambda _: approve(self.db, self.rule, quote['token']), range(8)))
        self.assertTrue(all(c == clicks[0] for c in clicks))
        saved = state(self.db, self.scope)
        self.assertEqual((saved['version'], saved['status']), (1, 'active'))
        self.assertEqual(saved['receipt']['replay']['net'], 492_000_000)
        self.assertEqual(saved['receipt']['spec'], quote['spec'])
        self.assertNotIn(quote['token'], json.dumps(saved))
        self.assertEqual(len(saved['history']), 1)

    def test_scope_financial_terms_and_evidence_must_match(self):
        quote = preview(self.db, self.rule)
        for changes in (dict(scope='another'), dict(evidence='new'), dict(fee=1), dict(owner='other')):
            with self.assertRaises(ValueError):
                approve(self.db, sample(**changes), quote['token'])
        self.assertEqual(state(self.db, self.scope)['version'], 0)

    def test_conflicting_preview_and_stale_approval(self):
        first = preview(self.db, self.rule)
        other = preview(self.db, self.rule)
        approve(self.db, self.rule, first['token'])
        with self.assertRaises(ValueError):
            approve(self.db, self.rule, other['token'])
        with self.assertRaises(ValueError):
            preview(self.db, sample(candidate='Second'))
        change(self.db, self.scope, 1, 'pause')
        with self.assertRaises(ValueError):
            approve(self.db, self.rule, first['token'])
        self.assertEqual(state(self.db, self.scope)['status'], 'paused')

    def test_rollback_previous_rule_without_repricing(self):
        first = approve(self.db, self.rule, preview(self.db, self.rule)['token'])
        change(self.db, self.scope, 1, 'pause')
        updated = sample(candidate='Second')
        second = approve(self.db, updated, preview(self.db, updated)['token'])
        self.assertEqual(second['version'], 3)
        with self.assertRaises(ValueError):
            change(self.db, self.scope, 1, 'rollback')
        restored = change(self.db, self.scope, 3, 'rollback', evidence=self.rule['evidence'])
        self.assertEqual(restored['receipt'], first['receipt'])
        self.assertEqual(restored['status'], 'active')
        off = change(self.db, self.scope, 4, 'rollback')
        self.assertEqual((off['status'], off['version'], off['receipt']), ('none', 5, None))
        self.assertFalse(off['canRollback'])

    def test_expired_quote_and_stale_rule(self):
        quote = preview(self.db, self.rule, now=10)
        with self.assertRaises(ValueError):
            approve(self.db, self.rule, quote['token'], now=quote['expires'])
        fresh = preview(self.db, self.rule, now=5000)
        approve(self.db, self.rule, fresh['token'], now=5001)
        stale = state(self.db, self.scope, evidence='new', now=5001)
        self.assertEqual(stale['status'], 'stale')
        self.assertFalse(stale['canRollback'])
        with self.assertRaises(ValueError):
            change(self.db, self.scope, 1, 'rollback', evidence='new', now=5001)
        self.assertEqual(state(self.db, self.scope, now=fresh['ruleUntil'])['status'], 'expired')

    def test_expired_prior_is_never_reactivated(self):
        t = preview(self.db, self.rule, now=10)
        approve(self.db, self.rule, t['token'], now=11)
        t2 = preview(self.db, self.rule, now=t['ruleUntil'])
        approve(self.db, self.rule, t2['token'], now=t['ruleUntil']+1)
        restored = change(self.db, self.scope, 2, 'rollback', now=t['ruleUntil']+2)
        self.assertEqual(restored['status'], 'none')

    def test_corrupted_receipt_cannot_be_presented_or_activated(self):
        from operations import transaction
        from shadow.gateway import reserve

        approve(self.db, self.rule, preview(self.db, self.rule)['token'])
        with transaction(self.db) as db:
            db.execute("UPDATE shadow_events SET receipt = replace(receipt, 'Swift', 'Corrupted')")
        with self.assertRaisesRegex(ValueError, 'integrity'):
            state(self.db, self.scope)
        event = dict(id='a', scope=self.scope, amount=1, duplicate=False, protected=False, routable=True)
        with self.assertRaisesRegex(ValueError, 'integrity'):
            reserve(self.db, self.scope, 1, self.rule['evidence'], event)
