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
