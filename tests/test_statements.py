from unittest import TestCase

from evidence.ordinary import review


def read(text, **choice):
    return review([text.encode()], {'0':choice})[0]


class StatementTests(TestCase):
    def test_dollar_aliases_and_trailing_adjustment(self):
        table = ('Type,Amount,Units,Currency\nService,1245,{0},{1}\n'
                 'Credit,15-,{0},{1}\nTotal,1230,{0},{1}')
        for unit in ('USD cents','US cents','USD_cents'):
            result = read(table.format(unit,'USD'))
            self.assertEqual(result['total'],'12.3')
            self.assertTrue(result['reconciled'])
            self.assertFalse(read(table.format(unit,'CAD'))['ready'])
        for bad in ('-15-', '(15)-', '15--', '15%-'):
            self.assertFalse(read(table.format('cents','USD').replace('15-',bad))['ready'])

    def test_group_checks_never_increase_the_bill(self):
        case = ('Type,Provider,Project,Amount,Currency\n'
                'Service,A,N,9,USD\nService,B,N,2,USD\n'
                'Subtotal,A,N,9,USD\nSubtotal,B,N,2,USD\nTotal,,,11,USD')
        self.assertTrue(read(case)['reconciled'])
        for row in ('Subtotal,B,N,2','Subtotal,A,N,9'):
            altered = read(case.replace(row,row+'.01'))
            self.assertFalse(altered['reconciled'])
            self.assertEqual(altered['residual'],'-0.01')
            self.assertEqual(altered['total'],'11')
            self.assertIn('group subtotal',altered['detail'])
        for changed in (case.replace('Subtotal,B','Subtotal,X'),
                        case.replace('Subtotal,B','Subtotal,A'),
                        case.replace('Total,,,','Service,A,N,5,USD\nTotal,,,')):
            self.assertFalse(read(changed)['ready'])

    def test_two_equations(self):
        case = ('Type,Amount,Currency\nService,100,USD\nCredit,-7,USD\nNew charges,93,USD\n'
                'Previous balance,33,USD\nPayment on previous balance,-15,USD\nAmount due,111,USD')
        r = read(case)
        self.assertEqual((r['total'],r['due'],r['reconciled']), ('93','111',True))
        self.assertIn('$18 left',r['detail'])
        generic = read(case.replace('Payment on previous balance','Payment'))
        self.assertNotIn('earlier bill',generic['detail'])
        for variant in (case.replace('111','111.01'),case.replace('93','93.01')):
            r = read(variant)
            self.assertFalse(r['reconciled'])
            self.assertNotIn('due',r)
            self.assertEqual(r['residual'],'-0.01')
        self.assertFalse(read(case.replace('33','1'))['ready'])
        self.assertFalse(read(case.replace('-15','15'))['ready'])
        self.assertFalse(read(case.replace('111,USD','111,CAD'))['ready'])

    def test_payment_is_not_a_negative_service(self):
        r = read('Type,Amount,Currency\nService,10,USD\nPayment,-7,USD\nAmount due,3,USD')
        self.assertEqual(r['total'],'10')
        self.assertEqual(r['due'],'3')
        self.assertFalse(r['reconciled'])

    def test_statement_links_require_consistent_keys_in_either_order(self):
        from unittest.mock import patch
        summary = [
            (2,['Invoice ID','Period','Type','Amount','Currency']),
            (3,['S','2026-09','New charges','105','USD']),
            (4,['S','2026-09','Previous balance','36','USD']),
            (5,['S','2026-09','Prior payment','-15','USD']),
            (6,['S','2026-09','Amount due','126','USD'])]
        detail = [
            (1,['Invoice ID','Period','Line ID','Type','Amount','Currency']),
            (2,['S','2026-09','A','Service','100','USD']),
            (3,['S','2026-09','B','Tax','5','USD'])]

        def check(a,b):
            with patch('evidence.tables.read',return_value=[(1,a),(2,b)]):
                return read('xlsx')

        for x,y in ((summary,detail),(detail,summary)):
            r=check(x,y)
            self.assertEqual((r['total'],r['due']),('105','126'))
            self.assertIn('matched by invoice',str(r['items']))
            self.assertNotIn('earlier bill',r['detail'])
        for j,change in ((0,'X'),(1,'2026-10'),(4,'CAD')):
            label = [*summary[-1][1]]
            label[j] = change
            self.assertFalse(check(detail,summary[:-1]+[(6,label)])['ready'])
        self.assertFalse(check(detail,summary+[summary[-1]])['ready'])
        altered = summary[:-1]+[(6,['S','2026-09','Amount due','126.01','USD'])]
        self.assertEqual(check(altered,detail)['residual'],'-0.01')

    def test_units_and_opaque_values_require_a_decision(self):
        text='Line ID,Type,Charge (USD or USD cents)\n1,Service,1245'
        q=read(text)['items'][0]['question']
        self.assertEqual(q['key'],'scale')
        self.assertEqual([read(text,scale=k)['total'] for k in ('major','cents')],['1245','12.45'])
        self.assertFalse(read(text,scale='skip')['ready'])
        self.assertEqual(read('Type,USD cents\nService,1245')['total'],'12.45')
        self.assertFalse(read('Type,USD cents,Currency\nService,1245,JPY')['ready'])
        self.assertFalse(read('Date,Amount paid,Currency\n2026-09,12,USD')['ready'])
        self.assertFalse(read('Type,Column B,Currency\nService,3,USD')['ready'])
        text='Line ID,Cost A,Cost B,Currency\n1,7,3,USD'
        q=read(text)['items'][0]['question']
        self.assertIn('Cost B',q['options'][1]['label'])
        self.assertEqual(read(text,amount='2')['total'],'3')
        self.assertFalse(read(text,amount='0')['ready'])
        self.assertEqual(read(text.replace('Cost A,Cost B','List price,Net amount'))['total'],'3')

    def test_meter_reading_and_itemized_ledger_have_different_authority(self):
        table='Line ID,Line type,Tokens,Currency,Amount\nA,Charge,800,USD,33\n,Statement total,,USD,33'
        self.assertTrue(read(table)['reconciled'])
        self.assertFalse(read(table.replace('Charge','Usage'))['reconciled'])

    def test_disjoint_project_partitions(self):
        from unittest.mock import patch
        fields=['Invoice ID','Project','Line ID','Service date','Amount','Currency']
        a=[(1,fields),(2,['A','one','11','2026-08-01','10','USD'])]
        b=[(1,fields),(2,['A','two','12','2026-08-01','20','USD'])]
        check=[(1,['Metric','Currency','Amount']),(2,['Statement total','USD','30'])]
        def imported(*sheets):
            with patch('evidence.tables.read', return_value=list(enumerate(sheets,1))):
                return read('book')
        for cases in ((a,b,check),(b,check,a)):
            self.assertEqual(imported(*cases)['total'],'30')
            self.assertTrue(imported(*cases)['reconciled'])
        self.assertFalse(imported(a,a,check)['ready'])
        b[1][1][0]='B'
        self.assertNotIn('total',imported(a,b,check))

    def test_informal_target_cannot_become_measured_exposure(self):
        bill=b'Line ID,Charge in USD cents,Currency\n1,1260,USD'
        deployment=b'Project,Model,Target adoption,Status\nA,X,60%,Planned'
        for files in ([bill,deployment],[deployment,bill]):
            r,doc=review(files)
            self.assertEqual(r['total'],'12.6')
            self.assertIn('target was 60%',str(r['operation']))
            self.assertIsNone(doc)
        r=review([deployment.replace(b'60%',b'60')])[0]
        self.assertNotIn('60%',str(r['operation']))
