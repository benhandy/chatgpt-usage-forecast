"""Small, fictional cross-sheet controls. Exercise the public review path."""
from unittest import TestCase
from unittest.mock import patch

from evidence.ordinary import review
from evidence.tables import Numeric


HEADER = ['Invoice ID', 'Account', 'Service date', 'Line ID', 'Project', 'Type', 'Amount', 'Currency']
A = ['001', 'private account', '2024-02-05', '01', 'East', 'Service', '12.00', 'USD']
B = ['001', 'private account', '2024-02-06', '02', 'West', 'Service', '8.00', 'USD']
CHECK = [['Invoice ID', 'Line type', 'Currency', 'Amount'], ['001', 'Invoice total', 'USD', '20.00']]


def workbook(*sheets, **choices):
    tables = [(i, list(enumerate(sheet, 1))) for i, sheet in enumerate(sheets, 1)]
    with patch('evidence.tables.read', return_value=tables):
        return review([b'book'], {'0': choices})[0]


def changed(row, i, value):
    record = row.copy()
    record[i] = value
    return record


class SheetJoin(TestCase):
    def test_no_period_one_account_one_service_month(self):
        summary = CHECK + [['001', 'Opening balance', 'USD', '8.25'],
                           ['001', 'Payment on prior balance', 'USD', '-2.15'],
                           ['001', 'Amount due', 'USD', '26.10']]
        detail = [HEADER, A, HEADER, B]
        for sheets in [(summary, detail), (detail, summary)]:
            r = workbook(*sheets)
            self.assertEqual((r['total'], r['due'], r['reconciled']), ('20', '26.1', True))
            self.assertIn('February 2024', str(r['items']))
            self.assertNotIn('private account', str(r))
        summary[-1][-1] = '26.11'
        r = workbook(detail, summary)
        self.assertEqual(r['residual'], '-0.01')
        self.assertFalse(r['reconciled'])
        self.assertNotIn('due', r)

    def test_different_missing_and_ambiguous_are_not_matches(self):
        for i, value in ((0, '1'), (1, 'elsewhere'), (1, ''), (2, '2024-03-01'), (2, ''), (3, '01'), (7, 'EUR')):
            with self.subTest(i=i, value=value):
                r = workbook([HEADER, A, changed(B, i, value)], CHECK)
                self.assertFalse(r['ready'])
                self.assertNotIn('elsewhere', str(r))
        for heading in ['Legal entity', 'Version', 'Original invoice ID', 'Account ID']:
            self.assertFalse(workbook([HEADER + [heading], A + ['a'], B + ['b']], CHECK)['ready'])
        for heading in ['Posting date', 'Invoice date', 'Date']:
            self.assertFalse(workbook([changed(HEADER, 2, heading), A, B], CHECK)['ready'])
        for summary in [[changed(CHECK[0], 0, 'Invoice number'), CHECK[1]],
                        [CHECK[0], changed(CHECK[1], 0, '1')],
                        [CHECK[0] + ['Month'], CHECK[1] + ['2024-03']],
                        [CHECK[0] + ['Account ID'], CHECK[1] + [A[1]]]]:
            self.assertFalse(workbook([HEADER, A, B], summary)['ready'])

    def test_reordered_projects_retain_subtotals_and_coordinates(self):
        def project(row, amount):
            return [HEADER, row, ['001', '', '', '', row[4], 'Project subtotal', amount, 'USD']]
        a = project(A, '12.00')
        b = [row[::-1] for row in project(B, '8.00')]
        b[0][:3] = ['Currency code', 'Line amount', 'Line type']
        for sheets in [(a, CHECK, b), (b, a, CHECK)]:
            r = workbook(*sheets)
            self.assertTrue(r['reconciled'])
            self.assertIn('amount B', str(r['items']))
            self.assertIn('amount G', str(r['items']))
            self.assertEqual(str(r['items']).count('group subtotal'), 2)
        b[-1][1] = '8.01'
        r = workbook(a, b, CHECK)
        self.assertFalse(r['reconciled'])
        self.assertEqual(r['residual'], '-0.01')
        self.assertIn('sheet 2', str(r['discrepancies']))

    def test_overlapping_projects_revisions_and_subsets(self):
        for second in (A, changed(B, 4, 'East'), changed(B, 3, '01'), changed(B, 1, 'other')):
            self.assertFalse(workbook([HEADER, A], [HEADER, second], CHECK, sheet='1')['ready'])
        self.assertFalse(workbook([HEADER, A], [HEADER, B], CHECK, CHECK)['ready'])
        self.assertFalse(workbook([HEADER, A], [HEADER, B + ['hidden']], CHECK)['ready'])
        self.assertFalse(workbook([HEADER + ['Revision'], A + ['01']],
                                  [HEADER + ['Revision'], B + ['02']], CHECK)['ready'])

    def test_credit_memo_with_an_explicit_invoice_and_disjoint_line(self):
        credit = ['001', A[1], A[2], '03', A[4], 'Credit memo', '-4.25', 'USD']
        summary = [CHECK[0], changed(CHECK[1], -1, '15.75')]
        r = workbook([HEADER, credit], summary, [HEADER, A, B])
        self.assertEqual(r['total'], '15.75')
        self.assertTrue(r['reconciled'])

    def test_vertical_controls_need_their_own_identity_and_currency(self):
        summary = [['Invoice ID', '001'], ['Service month', '2024-02'], ['Currency', 'USD'],
                   ['Invoice total', Numeric('20.00')], ['Unpaid prior balance', '7.00'],
                   ['Payment applied to prior balance', '-4.00'], ['Amount due', '23.00']]
        r = workbook([HEADER, A], summary, [HEADER, B])
        self.assertEqual((r['total'], r['due']), ('20', '23'))
        self.assertIn('Sheet 2 · row 7', str(r))
        for altered in (summary[1:], summary + [['Currency', 'EUR']], summary + [['Tax', '2.00']],
                        summary + [['Amount due', '23.00']], [['Invoice ID', '1']] + summary[1:]):
            self.assertFalse(workbook([HEADER, A, B], altered)['ready'])

    def test_typed_current_charge_proves_scale_but_ambiguous_text_does_not(self):
        row = A[:6] + ['12.345', 'KWD']
        def read(amount, **choices):
            return workbook([HEADER, row], [CHECK[0], ['001', 'Invoice total', 'KWD', amount]], **choices)
        for typed, expected in [(Numeric('12.345'), '12.345'), (Numeric('12345'), '12345')]:
            result = read(typed)
            self.assertEqual(result['total'], expected)
            self.assertTrue(result['reconciled'])
        self.assertEqual(read('12.345')['items'][0]['question']['key'], 'numbers')
        self.assertEqual(read('12.345', numbers='dot')['total'], '12.345')
        self.assertEqual(read('12.345', numbers='comma')['total'], '12345')
