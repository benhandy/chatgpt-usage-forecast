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
