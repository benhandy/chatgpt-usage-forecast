import csv
from datetime import date
import json
import unittest
from pathlib import Path

from connected.credits import credits
from workspace_api import midnight

EX = Path(__file__).resolve().parents[1] / 'examples'


class PoolTests(unittest.TestCase):
    def setUp(self):
        with (EX/'daily-credits.csv').open() as f:
            self.days = list(csv.DictReader(f))[:14]
        self.plan = json.loads((EX/'plan.json').read_bytes())
        self.members = [dict(workspace='north',days=self.days)]
        self.doc = dict(through='2025-04-14',payload=dict(workspaces=self.members,plan=self.plan))
        self.policy = dict(workspaces=['north'],complete_pool=True,metrics='full')

    def answer(self):
        return credits(self.doc,self.policy)

    def test_usage_is_not_an_invoice(self):
        ans = self.answer()
        self.assertEqual(ans['status'],'estimate')
        got = {k:v['value'] for k,v in ans['metrics'].items()}
        self.assertEqual(got, dict(used='5600',included='12000',pace='520',projected='13920',
                                   extra='1920',rate='0.06',overage='115.20',target='400'))
        self.assertIn('from 280 to 520', ans['detail'])
        self.assertIn('$0.00', ' '.join(ans['facts']))
        self.assertEqual(credits(self.doc,self.policy,'150')['metrics']['difference']['value'],'-34.80')
        del self.plan['overage_price_usd_per_credit']
        self.assertNotIn('overage',self.answer()['metrics'])
        self.days.pop()
        self.assertFalse(self.answer()['metrics'])

    def test_pool_completeness_is_operator_controlled(self):
        self.policy['complete_pool'] = False
        self.assertEqual(set(self.answer()['metrics']), {'used'})
        self.policy.update(metrics='usage',complete_pool=True)
        self.assertEqual(set(self.answer()['metrics']), {'used'})
        self.policy['workspaces'].append('south')
        self.assertFalse(self.answer()['metrics'])
        self.members.append(dict(workspace='south',days=self.days))
        self.policy['metrics'] = 'full'
        self.assertEqual(self.answer()['metrics']['overage']['value'], '950.40')
        self.members[-1]['workspace']='other'
        with self.assertRaises(ValueError):
            self.answer()

    def test_offline_page_projection(self):
        def page(rows,cursor,nxt):
            data=[]
            for row in rows:
                t=midnight(date.fromisoformat(row['date']))
                data.append(dict(start_time=t,end_time=t+86400,user_id=None,totals=dict(credits=row['credits'])))
            return dict(data=data,cursor=cursor,next_page=nxt,has_more=nxt is not None)
        a,b=page(self.days[:7],None,'next'),page(self.days[7:],'next',None)
        self.members[0]=dict(workspace='north',pages=[a,b])
        self.assertEqual(self.answer()['headline'],'$115.20')
        for pages in ([a],[a,a],[b],[a,b,b]):
            self.members[0]['pages']=pages
            with self.assertRaises(ValueError):
                self.answer()

    def test_missing_duplicate_and_foreign_day(self):
        last=self.days.pop()
        self.assertEqual(self.answer()['status'],'partial')
        for bad in [self.days[0], dict(date='2025-05-01',credits='50'), dict(last,credits='1e40')]:
            self.days.append(bad)
            with self.assertRaises(ValueError):
                self.answer()
            self.days.pop()
