import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from opportunities.service import query


class Integration(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)/'shadow.db'
        book = query(self.db, {'op':'list'})
        self.request = dict(snapshot=[book['fingerprint'],book['current']],
                            constraints=dict(budget=book['budget'],reserve=0,ceiling=None,exclude=[]))

    def test_plans_and_bill_use_same_selection(self):
        result = query(self.db, dict(self.request, op='plan'))
        self.assertEqual(result['plans']['fewest']['net'],652000000)
        self.assertEqual(result['plans']['largest']['net'],861000000)
        for strategy, amount in [('fewest',560),('largest',475)]:
            bill = query(self.db,dict(self.request,op='follow',strategy=strategy,scenario='matched'))
            item = next(r for r in bill['rows'] if r['id']=='extract')
            self.assertEqual(item['planned'],amount*1000000)
            self.assertIsNone(bill['verifiedSavings'])

    def test_binding_and_rejection(self):
        for fields in [dict(plan={}),dict(snapshot=['old','today']),dict(amount=0)]:
            with self.assertRaises(ValueError):
                query(self.db,dict(self.request,op='plan',**fields))
        with self.assertRaises(ValueError):
            query(self.db,dict(op='plan',constraints=self.request['constraints']))

    def test_approval_uses_selected_variant(self):
        def call(op, **fields):
            return query(self.db,dict(self.request,op='bundle-'+op,strategy='fewest',**fields))
        q = call('preview')
        with self.assertRaises(ValueError):
            query(self.db,dict(self.request,op='bundle-approve',strategy='largest',token=q['token']))
        self.assertEqual(call('approve',token=q['token'])['status'],'active')
        rule = query(self.db,dict(op='state',id='extract'))['receipt']
        self.assertEqual(rule['spec']['action'],'clean')
        self.assertEqual(rule['replay']['net'],160000000)

    def test_review_and_overview_use_duplicate_only(self):
        proposal = dict(self.request,strategy='fewest')
        initial = query(self.db,dict(proposal, op='overview'))
        self.assertEqual(initial['initial']['status'],'none')
        response = query(self.db,dict(proposal,op='choice',operation='show',id='extract'))
        self.assertEqual(response['metrics']['planned'],560000000)
        self.assertEqual(response['action'],'clean')

    def test_intermediate_plan_survives_review_approval_rollback_and_bill_checks(self):
        def call(op, strategy='step', **fields):
            return query(self.db,dict(self.request,op=op,strategy=strategy,**fields))

        selection = call('overview')['plans']['step']
        review = call('choice',operation='show',id='digest')
        self.assertEqual((review['action'],review['metrics']['planned']), ('clean',476_000_000))
        preview = call('bundle-preview')
        self.assertEqual(preview['spec']['plan'], selection)
        with self.assertRaises(ValueError):
            call('bundle-approve',strategy='alternative',token=preview['token'])
        active = call('bundle-approve',token=preview['token'])
        self.assertEqual(active['receipt']['spec']['strategy'], 'step')
        self.assertEqual(active['receipt']['spec']['plan'], selection)
        self.assertTrue(active['canRollback'])
        self.assertFalse(call('bundle-state',strategy='fewest')['canRollback'])
        self.assertEqual([r['id'] for r in active['receipt']['rules']], ['digest','extract','triage'])
        bill = call('follow',scenario='matched')
        self.assertEqual((bill['planned'],bill['actual'],bill['variance']),
                         (1_744_000_000,2_520_000_000,776_000_000))
        self.assertIsNone(bill['verifiedSavings'])

        paused = call('bundle-pause',version=active['version'])
        self.assertEqual(call('bundle-rollback',version=paused['version'])['status'], 'none')
        snapshot = self.request['snapshot']
        saved = query(self.db,dict(op='archive',snapshot=snapshot))['saved']
        self.assertEqual((saved['strategy'],saved['plan']), ('step',selection))
        historical = query(self.db,dict(op='archived-follow',snapshot=snapshot,
                                        digest=saved['digest'],scenario='matched'))
        self.assertTrue(historical['outcome']['receipt'])
        self.assertFalse(bill['outcome']['receipt'])
        self.assertEqual(historical['outcome']['records'][0]['verdict'], 'review')
        self.assertEqual({k:v for k,v in historical.items() if k!='outcome'},
                         {k:v for k,v in bill.items() if k!='outcome'})
        self.assertEqual(call('bundle-state')['status'], 'none')

    def test_missing_step_cannot_preview_another_plan(self):
        self.request['constraints']['ceiling'] = 140_000_000
        request = dict(self.request,strategy='step')
        self.assertIsNone(query(self.db,dict(request,op='overview'))['plans']['step'])
        with self.assertRaises(ValueError):
            query(self.db,dict(request,op='bundle-preview'))
