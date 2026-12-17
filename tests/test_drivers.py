"""Cross-check displayed charge evidence without relying on the UI."""
from decimal import Decimal
from unittest import TestCase

from opportunities.intake import analyze


def inspect(body):
    return analyze(dict(kind='csv', details=True, raw='date,provider,amount,currency\n' + body))


class DetailTests(TestCase):
    def test_aggregate_day_is_not_a_charge(self):
        result = inspect('2024-02-29,Pine,0.000000000001,CAD\n2024-02-29,Pine,2,CAD\n'
                         '2024-02-29,Elm,2,CAD')
        self.assertEqual(result['leadGap'], '0.000000000001')
        self.assertEqual(result['providers'][0]['entries'], [
            dict(date='2024-02-29', amount='2.000000000001', count=2)])
        self.assertNotIn('raw', result)
        self.assertIn('hint', analyze(dict(kind='csv', raw='x', details=1)))

    def test_largest_days_plus_remainder_reconcile_in_calendar_order(self):
        rows = [f'2024-04-{i:02},Oak,{i}.01,USD' for i in range(1, 31)]
        v = inspect('\n'.join(reversed(rows)))
        self.assertIsNone(v['leadGap'])
        provider = v['providers'][0]
        self.assertEqual(len(provider['entries']), 8)
        self.assertEqual(provider['entries'][0]['date'], '2024-04-23')
        self.assertEqual(provider['omitted'], 22)
        self.assertEqual(Decimal(provider['rest']), Decimal('253.22'))
        self.assertEqual(sum(Decimal(d['amount']) for d in provider['entries'])
                         + Decimal(provider['rest']), Decimal(v['total']))

    def test_credit_peak_is_native_exact_and_tie_aware(self):
        result = analyze(dict(kind='csv', details=True,
                              raw='credits,date\n0.000000000001,2024-03-01\n'
                                  '0.000000000001,2024-02-28\n0,2024-02-29'))
        self.assertEqual(result['peak'], dict(amount='0.000000000001', date='2024-02-28', count=2))
        self.assertNotIn('currency', result)
