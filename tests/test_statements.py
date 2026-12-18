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
