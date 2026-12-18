from unittest import TestCase
from unittest.mock import patch

from evidence.ordinary import review


def detail(invoice, n='100'):
    return [(1,['Invoice ID','Period','Line ID','Type','Amount','Currency']),
            (2,[invoice,'2026-02','L1','Service',n,'USD'])]


def summary(invoice, n='100'):
    return [(1,['Invoice ID','Period','Type','Amount','Currency']),
            (2,[invoice,'2026-02','Invoice total',n,'USD'])]


def book(*sheets):
    with patch('evidence.tables.read', return_value=list(enumerate(sheets,1))):
        return review([b'book'])[0]


class IndependentInvoices(TestCase):
    def test_equal_totals_and_reused_line_ids_stay_apart(self):
        result = book(detail('021'),summary('21'),detail('21'),summary('021'))
        self.assertTrue(result['ready'])
        self.assertNotIn('total',result)
        self.assertNotIn('due',result)
        self.assertEqual([(s['label'],s['amount']) for s in result['sections']],
                         [('Sheets 1, 4','$100'),('Sheets 2, 3','$100')])
        self.assertNotIn('021',str(result))

    def test_unmatched_and_partial_statements_never_pass(self):
        self.assertFalse(book(detail('01'),summary('1'))['ready'])
        result = book(detail('A'),summary('A'),detail('B'),summary('B','100.01'))
        self.assertFalse(result['ready'])
        self.assertNotIn('total',result)
        self.assertIn('Sheets 1, 2 · $100 billed',str(result['items'][0]['notes']))
        self.assertIn('0.01',str(result['items'][0]['notes']))

    def test_same_value_in_different_key_namespaces_does_not_match(self):
        s = summary('001')
        s[0][1][0] = 'Statement ID'
        self.assertFalse(book(detail('001'), s)['ready'])

    def test_cross_referenced_versions_are_not_independent(self):
        revised = detail('02')
        revised[0][1].append('Original invoice ID')
        revised[1][1].append('01')
        result = book(detail('01'), revised)
        self.assertFalse(result['ready'])
        self.assertNotIn('sections',result)
