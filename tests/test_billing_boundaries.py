"""Sums that agree numerically can still include unrelated money."""
from unittest import TestCase

from evidence.ordinary import review


class BillingBoundaries(TestCase):
    def test_provisional_or_conflicting_evidence(self):
        for text in (
            'Planned spend\nDescription,Amount,Currency\nService,20,USD\nTotal,20,USD',
            'Type,Description,Amount,Currency\nService,Credit memo,20,USD\nTotal,,20,USD',
            'Type,Status,Amount,Currency\nService,Draft,20,USD\nTotal,,20,USD',
            'Type,Tax,Amount,Currency\nService,3,20,USD\nTotal,3,20,USD',
            'Type,Scale,Amount,Currency\nService,cents,20,USD\nTotal,cents,20,USD',
            'Type,,Amount,Currency\nService,10,20,USD\nTotal,10,20,USD',
            'Service month,Type,Amount,Currency\n2026-03,Service,20,USD\n2026-04,Total,20,USD',
            'Service month,Service Date,Type,Amount,Currency\n2026-03,2026-04-02,Service,20,USD\n,,Total,20,USD',
        ):
            with self.subTest(text=text):
                self.assertFalse(review([text.encode()])[0]['ready'])

    def test_one_account_for_balance(self):
        for dimension in ['Provider','Entity','Account','Project']:
            rows = (dimension + ',Description,Amount,Currency\nX,Service,10,USD\nX,Previous balance,6,USD\n'
                    'Y,Payment on previous balance,-4,USD\nX,Amount due,12,USD')
            self.assertFalse(review([rows.encode()])[0]['ready'])
            self.assertEqual(review([rows.replace('Y,','X,').encode()])[0]['due'],'12')

    def test_no_cross_account_shortcut_or_sign_drift(self):
        data = b'Amount,Cost,Currency\n24,20,USD'
        layout = review([data],{'0':{'amount':'1'}})[0]['items'][0]['layout']
        self.assertFalse(review([data.replace(b'24,20',b'24-,20-')],memory={
            layout['key']:layout['value']})[0]['ready'])
        scoped = b'Account,Amount,Cost,Currency\nExample,24,20,USD'
        self.assertNotIn('layout',review([scoped],{'0':{'amount':'2'}})[0]['items'][0])

    def test_unusable_charge_column_keeps_critical_alarm(self):
        q = b'Case ID,Critical,Baseline Pass,Candidate Pass\nZ,true,true,false'
        q_money = q.replace(b'Pass\n',b'Pass,Amount,Currency\n') + b',3,USD'
        for files in [[q_money],[q,b'Amount,Currency\n,USD'],[q,b'Cost,Amount,Currency\n8,7,USD']]:
            v,_ = review(files)
            self.assertFalse(v['ready'])
            self.assertTrue(v['operation']['critical'])
            self.assertNotIn('total',v)
        blank,_ = review([q.replace(b'Z,',b',')])
        self.assertIn('withheld',str(blank['operation']['facts']))
