from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from opportunities.fixtures import demo
from opportunities.service import book, handle


class Inbox(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/'rules.db'
        self.data=demo()

    def test_high_usage_does_not_mean_waste(self):
        v=book(self.data,'2025-07-01')
        self.assertEqual(v['benefit'],861000000)
        self.assertEqual(v['amount'],7940000000)
        self.assertEqual(v['rows'][0]['id'],'triage')
        self.assertIsNone(max(v['rows'], key=lambda r:r['units'])['pick'])
        self.assertNotIn('actor', v['rows'][0])
        self.assertEqual(v['totals']['unallocated'],'310')

    def test_explicit_actor_and_unsupported_states(self):
        v=book(self.data,'2025-07-01',True)
        self.assertEqual(v['rows'][0]['actor'],'svc-inbox')
        self.assertFalse(next(r for r in v['rows'] if r['id']=='workspace')['pick'])
        self.assertEqual(book(self.data,'2025-08-01')['benefit'],0)
        self.data['evidence']['statement']='1.00'
        self.assertEqual(book(self.data,'2025-07-01')['benefit'],0)
        self.data['evidence']['rows'][0]['prompt']='deny'
        with self.assertRaises(ValueError):
            book(self.data,'2025-07-01')

    def test_approval_binding(self):
        call=lambda op,**kw: handle(self.db,dict(op=op,id='triage',**kw),self.data,True)
        q=call('preview')
        with self.assertRaises(ValueError):
            call('approve',token=q['token'],action='clean')
        self.data['budget']+=1
        with self.assertRaises(ValueError):
            call('approve',token=q['token'])
        self.data['budget']-=1
        receipt=call('approve',token=q['token'])
        self.assertEqual(receipt['receipt']['replay']['net'],492000000)
        self.assertEqual(call('approve',token=q['token']),receipt)
        self.assertEqual(call('rollback',version=1)['status'],'none')

    def test_fractional_rollout_does_not_offer_an_empty_action(self):
        self.data['evidence']['rows'][0].update(duplicates=1,overlap=1,eligible=42,outcomes=9999)
        self.data['terms']['triage'].update(rollout=50,routeFee=0)
        q=handle(self.db,dict(op='preview',id='triage'),self.data,True)
        self.assertEqual(q['spec']['action'],'route')

    def test_excessive_reference_does_not_round_in_browser(self):
        self.data['terms']['triage']['priorCalls']=10**12
        with self.assertRaises(ValueError):
            book(self.data,'2025-07-01')

    def test_aging_snapshot_invalidates_previous_approval(self):
        from evidence.follow import synthetic_validation
        from unittest.mock import patch
        from datetime import datetime, timezone
        terms=self.data['terms']['triage']
        terms['evaluation']=synthetic_validation(terms['evaluation'], 'triage')
        def call(op,**kw):
            return handle(self.db,dict(op=op,id='triage',**kw),self.data,False)
        with patch('opportunities.service.utc') as now:
            now.return_value=datetime(2025,7,1,tzinfo=timezone.utc)
            call('approve',token=call('preview')['token'])
            now.return_value=datetime(2025,7,10,tzinfo=timezone.utc)
            self.assertEqual(call('state')['status'],'stale')

    def test_owner_followthrough(self):
        def review(op, **kw):
            return handle(self.db,dict(op=op,id='triage',**kw),self.data,True)
        opened=review('show')
        self.assertEqual(review('start',version=opened['version'])['status'],'reviewing')
        with self.assertRaises(ValueError):
            review('start',version=opened['version'])

    def test_future_record_and_inconsistent_success_counts(self):
        from unittest.mock import patch
        from datetime import datetime, timezone
        self.data['evidence']['rows'][1]['outcomes']=4500
        v=book(self.data,'2025-07-01')
        self.assertIsNone(next(r for r in v['rows'] if r['id']=='extract')['pick'])
        self.data['evidence']['recorded']='2025-07-01T18:00:00Z'
        with patch('opportunities.service.utc',return_value=datetime(2025,7,1,12,tzinfo=timezone.utc)):
            with self.assertRaises(ValueError):
                handle(self.db,dict(op='list'),self.data,False)

    def test_cache_isolation_and_revalidation(self):
        from opportunities.service import query
        import json
        file=self.db.with_suffix('.json')
        file.write_text(json.dumps(self.data))
        def fetch(op):
            return query(self.db,dict(op=op),file)
        self.assertIn('actor',fetch('actors')['rows'][0])
        self.assertNotIn('actor',fetch('list')['rows'][0])
        self.assertEqual(fetch('list')['budget'],7300000000)
        self.data['budget']+=1
        file.write_text(json.dumps(self.data))
        self.assertEqual(fetch('list')['budget'],7300000001)
        file.write_text('{')
        with self.assertRaises(ValueError):
            fetch('list')

    def test_stale_page_cannot_preview_new_contract(self):
        v=handle(None,dict(op='list'),self.data,True)
        request=dict(op='preview',id='triage',snapshot=[v['fingerprint'],v['current']])
        self.data['terms']['triage']['routeFee']+=1
        with self.assertRaises(ValueError):
            handle(self.db,request,self.data,True)

    def test_receipts_cannot_cross_currency(self):
        call=lambda op,**kw: handle(self.db,dict(op=op,id='triage',**kw),self.data,True)
        call('approve',token=call('preview')['token'])
        self.data['evidence']['currency']='EUR'
        self.assertEqual(call('state')['status'],'none')
