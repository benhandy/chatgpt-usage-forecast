"""One planned action gets its own quote and existing single-rule lifecycle."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from opportunities import service
from opportunities.engine import price


class MemberReview(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / 'rules.db'
        view = service.query(self.db, dict(op='list'))
        self.plan = dict(snapshot=[view['fingerprint'], view['current']], strategy='fewest',
                         constraints=dict(budget=view['budget'], reserve=0, ceiling=None, exclude=[]))

    def call(self, op, **fields):
        return service.query(self.db, dict(self.plan, op='bundle-' + op, **fields))

    def rule(self, op, id='extract', **fields):
        return service.query(self.db, dict(op=op, id=id, **fields))

    def test_selected_cleanup_has_its_own_price_receipt_and_rollback(self):
        combined = self.call('preview')
        independent = self.rule('preview')
        quote = self.call('member-preview', id='extract')
        self.assertEqual(independent['spec']['action'], 'both')
        self.assertEqual(quote['spec']['action'], 'clean')
        self.assertEqual(quote['bill'], 7_780_000_000)
        self.assertEqual(quote['bill'] - combined['spec']['plan']['bill'], 492_000_000)
        self.assertEqual((quote['item']['after'], quote['item']['fee'], quote['item']['net']),
                         (540_000_000, 20_000_000, 160_000_000))
        self.assertEqual(self.rule('state')['version'], 0)
        for other in (combined, independent):
            with self.assertRaises(ValueError):
                self.call('member-approve', id='extract', token=other['token'])
        token = quote['token']
        result = self.call('member-approve', id='extract', token=token)
        self.assertEqual(result, self.call('member-approve', id='extract', token=token))
        self.assertEqual(self.rule('state'), result)
        replay = result['receipt']['replay']
        self.assertEqual((replay['routed'], replay['skipped'], replay['protected']), (0, 1500, 1000))
        self.assertEqual(self.rule('state', 'triage')['version'], 0)
        self.assertEqual(self.call('state')['conflicts'], ['extract'])
        self.assertEqual(self.call('state')['history'], [])
        self.assertIsNone(service.query(self.db, dict(op='archive', snapshot=self.plan['snapshot']))['saved'])
        self.rule('pause', version=result['version'])
        cleared = self.rule('rollback', version=result['version'] + 1)
        self.assertEqual(cleared['status'], 'none')
        self.assertEqual([h['operation'] for h in cleared['history']], ['rollback', 'pause', 'approve'])
        self.assertFalse(self.call('state')['conflicts'])
        with self.assertRaises(ValueError):
            self.call('approve', token=combined['token'])

    def test_member_rollback_keeps_a_different_previous_action_paused(self):
        old = self.rule('approve', token=self.rule('preview')['token'])
        self.rule('pause', version=old['version'])
        quote = self.call('member-preview', id='extract')
        new = self.call('member-approve', id='extract', token=quote['token'])
        self.assertIn('memberReview', new['receipt'])
        self.assertEqual(new['receipt']['spec']['action'], 'clean')
        restored = self.rule('rollback', version=new['version'])
        self.assertEqual(restored['receipt']['spec']['action'], 'both')
        self.assertEqual(restored['status'], 'paused')

    def test_matching_optimum_still_needs_its_own_confirmation(self):
        quote = self.call('member-preview', id='triage')
        self.assertEqual(quote['bill'], 7_448_000_000)
        token = quote['token']
        with self.assertRaises(ValueError):
            self.rule('approve', 'triage', token=token)
        with self.assertRaises(ValueError):
            self.call('approve', token=token)
        for changes in (dict(id='extract'), dict(id='triage', strategy='largest'),
                        dict(id='triage', constraints=dict(self.plan['constraints'], reserve=1))):
            with self.assertRaises(ValueError):
                self.call('member-approve', token=token, **changes)
        approved = self.call('member-approve', id='triage', token=token)
        self.assertEqual(approved['receipt']['replay']['routed'], 8000)
        with patch('shadow.registry.clock', return_value=quote['ruleUntil']):
            self.assertEqual(self.rule('state', 'triage')['status'], 'expired')

    def test_only_selected_actions_and_current_prices_can_be_approved(self):
        for fields in [dict(id='digest'), dict(id='research'), dict(id='unknown'),
                       dict(id='extract', action='both'), dict(id='extract', fee=0),
                       dict(id='extract', snapshot=['old', 'today']),
                       dict(id='extract', constraints=dict(self.plan['constraints'], exclude=['extract']))]:
            with self.assertRaises(ValueError):
                self.call('member-preview', **fields)
        quote = self.call('member-preview', id='extract')

        def changed(*args):
            return dict(price(*args), fee=0)

        with patch('opportunities.decision.price', side_effect=changed), self.assertRaises(ValueError):
            self.call('member-approve', id='extract', token=quote['token'])
        with patch('shadow.registry.clock', return_value=quote['expires']), self.assertRaises(ValueError):
            self.call('member-approve', id='extract', token=quote['token'])
        self.assertEqual(self.rule('state')['status'], 'none')
