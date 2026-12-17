"""The least-setup selection must survive previews, writes and single-row reads."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from opportunities import service
from opportunities.fixtures import demo
from shadow.portfolio import handle


class Bundle(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'rules.db'
        self.data = demo()
        self.view = dict(service.book(self.data, '2025-07-01'), simulated=True)
        self.limits = dict(budget=7300000000, reserve=0, ceiling=None, exclude=[])
        selected = {'triage': 'route', 'extract': 'clean'}
        items = [dict(p, id=r['id']) for r in self.view['rows'] for p in r['plans']
                 if selected.get(r['id']) == p['action']]
        self.plan = dict(items=items, net=652000000, fee=120000000, bill=7288000000,
                         headroom=12000000, stress={'Slower adoption': 459000000})

    def call(self, op, *, now=100, strategy='fewest', pricing='pricing-1', **fields):
        return handle(self.path, self.view, self.limits, strategy, self.plan, dict(op=op, **fields),
                      now=now, pricing=pricing)

    def single(self, op, item='extract', **kw):
        with patch('shadow.registry.clock', return_value=100):
            return service.dispatch(self.path, dict(op=op, id=item, **kw), self.view)

    def test_exact_replay_and_frozen_receipts(self):
        self.assertEqual(self.view['rows'][1]['pick']['action'], 'both')
        quote = self.call('preview')
        self.assertEqual(self.single('state')['version'], 0)
        self.assertEqual(quote['spec']['items'][1]['spec']['action'], 'clean')
        current = self.call('approve', token=quote['token'])
        self.assertEqual(current['status'], 'active')
        frozen = current['receipt']
        self.assertEqual(frozen['spec'], quote['spec'])
        self.assertEqual(frozen['spec']['constraints'], self.limits)
        self.assertTrue(current['selected'])
        self.assertTrue(current['canRollback'])
        self.assertNotIn(quote['token'], json.dumps(current))
        self.assertNotIn('svc-inbox', json.dumps(current))
        self.assertEqual(frozen['spec']['plan']['net'], 652000000)
        rules = {r['id']: r['receipt'] for r in frozen['rules']}
        self.assertEqual(rules['extract']['replay']['routed'], 0)
        self.assertEqual(rules['extract']['replay']['skipped'], 1500)
        self.assertEqual(rules['extract']['replay']['net'], 160000000)
        self.assertEqual(self.single('state')['receipt'], rules['extract'])
        self.assertEqual(self.single('state', 'triage')['receipt'], rules['triage'])
        paused = self.call('pause', version=current['version'])
        self.assertEqual(paused['status'], 'paused')
        self.assertEqual(paused['receipt'], frozen)
        clear = self.call('rollback', version=paused['version'])
        self.assertEqual(clear['status'], 'none')
        self.assertEqual(len(clear['history']), 3)
        for item in ('extract', 'triage'):
            self.assertEqual(self.single('state', item)['status'], 'none')

    def test_preview_binds_constraints_strategy_version_plan_and_expiry(self):
        quote = self.call('preview')
        for kw in [dict(strategy='largest'), dict(pricing='pricing-2'),
                   dict(action='both'), dict(now=quote['expires'])]:
            with self.assertRaises(ValueError):
                self.call('approve', token=quote['token'], **kw)
        self.limits['ceiling'] = 121000000
        with self.assertRaises(ValueError):
            self.call('approve', token=quote['token'])
        self.limits['ceiling'] = None
        self.plan['stress']['Slower adoption'] += 1
        with self.assertRaises(ValueError):
            self.call('approve', token=quote['token'])
        self.assertEqual(self.call('state')['status'], 'none')

    def test_reject_unknown_empty_or_mutated_actions(self):
        for plan in (None, dict(self.plan, items=[]), dict(self.plan, net=0),
                     dict(self.plan, items=self.plan['items']*2)):
            with self.assertRaises(ValueError):
                handle(self.path, self.view, self.limits, 'fewest', plan, dict(op='preview'))
        self.plan['items'][1]['action'] = 'both'
        with self.assertRaises(ValueError):
            self.call('preview')

    def test_expired_stale_and_unselected_states(self):
        quote = self.call('preview')
        self.call('approve', token=quote['token'])
        self.assertFalse(self.call('state', strategy='downside')['selected'])
        with self.assertRaises(ValueError):
            self.call('rollback', strategy='downside', version=1)
        self.assertEqual(self.call('state', now=quote['ruleUntil'])['status'], 'expired')
        self.assertEqual(self.call('state', pricing='pricing-2')['status'], 'stale')
        self.view['fingerprint'] = 'updated'
        self.assertEqual(self.call('state')['status'], 'stale')
        self.assertIsNone(self.call('state')['receipt'])
        self.assertIsNone(self.call('state', now=quote['ruleUntil'])['receipt'])
        self.assertIsNone(self.single('state')['receipt'])
        self.assertEqual(self.call('state')['history'][0]['operation'], 'approve')
        with self.assertRaises(ValueError):
            self.call('approve', token=quote['token'])

    def test_drop_member_on_failure_and_keep_quote_for_retry(self):
        from shadow import registry

        real = registry.activate
        token = self.call('preview')['token']

        def fail(db, spec, *args, **kwargs):
            if spec['action'] == 'clean':
                raise ValueError('member failure')
            return real(db, spec, *args, **kwargs)

        with patch.object(registry, 'activate', side_effect=fail):
            with self.assertRaisesRegex(ValueError, 'member failure'):
                self.call('approve', token=token)
        self.assertEqual(self.single('state', 'triage')['version'], 0)
        self.assertEqual(self.call('state')['version'], 0)
        self.assertEqual(self.call('approve', token=token)['status'], 'active')

    def test_retry_concurrency_and_old_quote(self):
        from concurrent.futures import ThreadPoolExecutor

        quote = self.call('preview')
        other = self.call('preview')
        with ThreadPoolExecutor(6) as workers:
            results = list(workers.map(lambda _: self.call('approve', token=quote['token']), range(10)))
        self.assertTrue(all(item == results[0] for item in results))
        self.assertEqual(len(results[0]['history']), 1)
        self.assertEqual(self.single('state')['version'], 1)
        with self.assertRaises(ValueError):
            self.call('approve', token=other['token'])
        self.call('rollback', version=1)
        with self.assertRaises(ValueError):
            self.call('approve', token=other['token'])

    def test_later_individual_edit_refuses_group_rollback(self):
        token = self.call('preview')['token']
        approved = self.call('approve', token=token)
        self.single('pause', version=1)
        state = self.call('state')
        self.assertEqual(state['status'], 'changed')
        self.assertFalse(state['canRollback'])
        self.assertEqual(state['receipt'], approved['receipt'])
        for op in ('pause', 'rollback'):
            with self.assertRaises(ValueError):
                self.call(op, version=1)
        self.assertEqual(self.single('state', 'triage')['version'], 1)
        self.assertEqual(self.single('state')['version'], 2)

    def test_individual_rules_invalidate_batch_even_after_rollback(self):
        token = self.call('preview')['token']
        q = self.single('preview')
        self.single('approve', token=q['token'])
        self.assertEqual(self.call('state')['conflicts'], ['extract'])
        with self.assertRaises(ValueError):
            self.call('preview')
        self.single('rollback', version=1)
        self.assertEqual(self.call('state')['conflicts'], [])
        with self.assertRaises(ValueError):
            self.call('approve', token=token)

    def test_group_rejects_changed_or_corrupt_receipt(self):
        from operations import transaction
        q = self.call('preview')
        self.call('approve', token=q['token'])
        with transaction(self.path) as db:
            db.execute("UPDATE shadow_events SET receipt=replace(receipt, 'fewest', 'downside')")
        with self.assertRaisesRegex(ValueError, 'integrity'):
            self.call('state')

    def test_roll_back_preserves_preexisting_pause(self):
        q = self.single('preview')
        prior = self.single('approve', token=q['token'])['receipt']
        self.single('pause', version=1)
        portfolio = self.call('preview')
        self.call('approve', token=portfolio['token'])
        self.call('rollback', version=1)
        restored = self.single('state')
        self.assertEqual(restored['receipt'], prior)
        self.assertEqual(restored['status'], 'paused')
