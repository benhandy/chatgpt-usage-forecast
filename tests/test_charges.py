import unittest
from evidence.charges import Invalid, Question, SCALE, amounts, day, number, summarize


class Columns(unittest.TestCase):
    def test_signed_scale(self):
        self.assertEqual(number('(1.000,01)', 'comma', '', 'EUR', 1), -100001*SCALE//100)
        self.assertEqual(number('1', 'dot', 'minor', 'KWD', 1), SCALE//1000)
        self.assertEqual(number('1', 'dot', 'minor', 'JPY', 1), SCALE)
        self.assertEqual(number('0.000000000001', 'dot', '', 'USD', 1), 1)
        for bad in ('1.234,3', '1.0e6', '0.0000000000001', 'NaN', '€9'):
            with self.assertRaises(Invalid):
                number(bad, 'dot', '', 'USD', 2)

    def test_ambiguity(self):
        data = dict(date='03/04/2026', currency='USD', amount='1,234', type='service')
        fields = list(data)
        def solve(**choices):
            return summarize([(2, data)], fields, amounts(fields), None, choices)
        with self.assertRaises(Question) as q:
            solve()
        self.assertEqual(q.exception.data['key'], 'dates')
        with self.assertRaises(Question):
            solve(dates='mdy')
        self.assertEqual(solve(dates='mdy',numbers='dot')['rows'][0]['amount'], '1234')
        self.assertEqual(solve(dates='dmy',numbers='comma')['rows'][0]['amount'], '1.234')
        self.assertEqual(day('2026-03-08T23:30:00-04:00', None, 3)[0].day, 8)
