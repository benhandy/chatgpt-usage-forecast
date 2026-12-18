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


def ledger(body):
    result = inspect(body)
    return {k: result[k] for k in ('start', 'end', 'currency', 'total', 'providers', 'days')}


def compare(current, earlier, scope=True):
    return analyze(dict(kind='period', current=current, earlier=earlier, sameScope=scope))


class PeriodTests(TestCase):
    def test_distinguish_size_change_offset_and_absent_days(self):
        earlier = ledger('2024-03-01,North,20,GBP\n2024-03-02,South,2,GBP')
        current = ledger('2024-03-08,North,19,GBP\n2024-03-09,South,4,GBP')
        result = compare(current, earlier)
        self.assertEqual([result[k] for k in ('delta', 'increases', 'decreases')], ['1', '2', '1'])
        self.assertEqual(result['rows'][0], dict(name='South', prior='2', now='4', delta='2',
                         pairs=[dict(date='2024-03-09', earlier='2024-03-02', prior='2', now='4', delta='2')]))
        current = ledger('2024-03-08,South,4,GBP\n2024-03-09,North,19,GBP')
        self.assertFalse(compare(current, earlier)['rows'][0]['pairs'])

    def test_alias_changes_are_not_matched_or_imputed(self):
        earlier = ledger('2024-02-29,Birch,7,EUR\n2024-02-29,Pine,0,EUR')
        current = ledger('2024-03-01,BIRCH,7,EUR\n2024-03-01,Pine,0,EUR')
        result = compare(current, earlier)
        self.assertTrue(result['weekdayShift'])
        self.assertEqual(result['delta'], '0')
        self.assertEqual([(r['name'], r['prior'], r['now'], r['delta']) for r in result['rows']],
                         [('BIRCH', None, '7', '7'), ('Pine', '0', '0', '0'), ('Birch', '7', None, '-7')])
        self.assertFalse(any(r['pairs'] for r in result['rows']))

    def test_one_trillionth_and_zero_base(self):
        earlier = ledger('2024-01-01,A,0,USD')
        current = ledger('2024-02-01,A,0.000000000001,USD')
        self.assertEqual(compare(current, earlier)['delta'], '0.000000000001')
        self.assertEqual(compare(ledger('2024-03-01,A,0,USD'), current)['delta'], '-0.000000000001')

    def test_malformed_context_and_unequal_windows_cannot_produce_a_result(self):
        earlier = ledger('2024-03-01,A,0,USD')
        current = ledger('2024-03-08,A,5,USD')
        for bad in (current, {**earlier, 'total': '1'}, {**earlier, 'days': True},
                    {**earlier, 'currency': 'EUR'}, {**earlier, 'start': '2024-02-29'},
                    {**earlier, 'budget': '0'}, {**earlier, 'providers': [None]},
                    {**earlier, 'providers': earlier['providers'] * 2},
                    ledger('2024-01-01,A,1,USD\n2024-01-03,A,4,USD'),
                    ledger('2024-01-01,A,1,USD\n2024-01-02,A,4,USD')):
            self.assertEqual(set(compare(current, bad)), {'hint'})
        for scope in (None, 1, False, 'true'):
            self.assertIn('hint', compare(current, earlier, scope))
        for change in ({'rest': '5'}, {'entries': []}, {'amount': '0'}, {'omitted': 4}):
            self.assertIn('hint', compare({**current, 'providers': [current['providers'][0] | change]}, earlier))

    def test_irregular_coverage_never_fills_missing_dates(self):
        earlier = ledger('2024-01-01,A,1,USD\n2024-01-03,A,4,USD')
        current = ledger('2024-02-01,A,1,USD\n2024-02-03,A,4,USD')
        self.assertIn('missing dates', compare(current, earlier)['hint'])

    def test_one_large_charge_or_duplicate_zero_cannot_hide_inside_a_day(self):
        now = ledger('2024-03-08,A,0,USD')
        previous = ledger('2024-03-01,A,0,USD')
        row = now['providers'][0]
        entry = row['entries'][0]
        for value, count in (('0', 2), ('1000000000000000', 1), ('1999999999999999.999999999998', 2)):
            entry['count'] = count
            now['total'] = row['amount'] = entry['amount'] = value
            self.assertIn('hint', compare(now, previous))
        now['total'] = row['amount'] = entry['amount'] = '1999999999999999.999999999997'
        self.assertEqual(compare(now, previous)['delta'], now['total'])
