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
        for j,change in ((0,'X'),(1,'2026-10'),(4,'CAD')):
            label = [*summary[-1][1]]
            label[j] = change
            self.assertFalse(check(detail,summary[:-1]+[(6,label)])['ready'])
        self.assertFalse(check(detail,summary+[summary[-1]])['ready'])
        altered = summary[:-1]+[(6,['S','2026-09','Amount due','126.01','USD'])]
        self.assertEqual(check(altered,detail)['residual'],'-0.01')
