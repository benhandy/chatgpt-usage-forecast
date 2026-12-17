import json
from datetime import datetime, timezone
from pathlib import Path
import unittest
from unittest.mock import patch

import forecast
from opportunities.intake import analyze

ROOT = Path(__file__).resolve().parents[1]
MANUAL = dict(kind='manual', start='2025-02-01', end='2025-02-28', currency='USD', total='840')
HEADER = 'date,provider,amount,currency\n'
FIRST = '2025-02-10,One,440,USD\n'
SECOND = '2025-02-27,Two,400,USD\n'
MAPPING = dict(date='0', provider='1', amount='2', currency='3')


def upload(raw, **kwargs):
    return dict(kind='csv', raw=raw, **kwargs)


class IntakeTests(unittest.TestCase):
    def rejected(self, data, fragment=''):
        result = analyze(data)
        self.assertEqual(result.keys(), {'hint'})
        self.assertTrue(result['hint'])
        self.assertIn(fragment, result['hint'])
        self.assertNotIn('HiddenDetail', json.dumps(result))

    def test_manual_then_charges_replacement_is_independent(self):
        original = analyze(dict(MANUAL, budget='900', providers=[]))
        self.assertEqual(original, dict(MANUAL, budget='900', difference='-60', days=28,
                                        providers=[], count=1, unallocated='840'))
        for budget in ({}, {'budget': ''}):
            without = analyze(MANUAL | budget)
            self.assertIsNone(without['budget'])
            self.assertIsNone(without['difference'])
        charges = analyze(upload(HEADER + SECOND + FIRST))
        self.assertEqual(charges, dict(kind='charges', start='2025-02-10', end='2025-02-27',
                                       count=2, days=2, total='840', currency='USD',
                                       gaps=dict(count=1, ranges=[['2025-02-11', '2025-02-26']]),
                                       providers=[dict(name='One', amount='440'), dict(name='Two', amount='400')],
                                       budget=None, difference=None, unallocated='0'))
        changed = analyze(upload(HEADER + FIRST + SECOND.replace('400', '410')))
        self.assertEqual(changed['total'], '850')
        self.assertIsNone(changed['budget'])
        self.assertEqual(original['difference'], '-60')
        self.assertEqual(json.loads(json.dumps(charges)), charges)

    def test_budget_sign_and_zero_retained(self):
        for total, budget, delta in [('0', '0', '0'), ('0', '2', '-2'), ('2', '0', '2'),
                                     ('0.001', '0.000999999999', '0.000000000001'),
                                     ('39.00', '39', '0')]:
            with self.subTest(total=total, budget=budget):
                manual = analyze(dict(MANUAL, total=total, budget=budget))
                charges = analyze(upload(HEADER + FIRST.replace('440', total), budget=budget))
                for result in (manual, charges):
                    self.assertEqual(result['difference'], delta)
                    self.assertEqual(result['budget'], budget)

    def test_gaps_have_inclusive_endpoints_and_bounded_output(self):
        dates = ['2024-03-09', '2024-02-28', '2024-03-01', '2024-03-04', '2024-03-06']
        raw = HEADER + ''.join(f'{d},Oak,0,USD\n' for d in dates)
        self.assertEqual(analyze(upload(raw))['gaps'], dict(count=4, ranges=[
            ['2024-02-29', '2024-02-29'], ['2024-03-02', '2024-03-03'],
            ['2024-03-05', '2024-03-05']]))
        self.assertNotIn('gaps', analyze(upload(HEADER + FIRST)))
        self.assertNotIn('gaps', analyze(upload(HEADER + FIRST + SECOND.replace('27', '11'))))

    def test_recompare_without_resending_charges(self):
        raw = (ROOT / 'web/inbox/charges.csv').read_text(encoding='utf-8')
        for value in ('250', '247.75', '247.750000000001', '0', ''):
            v = analyze(upload(raw, budget=value))
            request = dict(kind='compare', total=v['total'], budget=value)
            self.assertEqual(analyze(request), dict(budget=v['budget'], difference=v['difference']))
        self.assertEqual(analyze(request), dict(budget=None, difference=None))
        for invalid in (dict(raw=raw), dict(total=1), dict(total='1e2'), dict(total=None),
                        dict(budget='-1'), dict(budget='9' * 16), dict(total='9' * 21)):
            self.rejected(request | invalid)
        self.rejected(dict(kind='compare', total='2'))
        self.rejected(upload('date,credits\n2025-01-02,5', budget='25'))

    def test_large_aggregate_does_not_relax_per_row_limits(self):
        high = '999999999999999.999999999999'
        raw = HEADER + FIRST.replace('440', high) + SECOND.replace('400', high)
        total = analyze(upload(raw))['total']
        self.assertEqual(total, '1999999999999999.999999999998')
        self.assertEqual(analyze(dict(kind='compare', total=total, budget=high)),
                         dict(budget=high, difference=high))
        self.rejected(upload(HEADER + FIRST.replace('440', total)))
        self.rejected(dict(MANUAL, total=total))

    def test_partial_manual_split_and_equal_contributions(self):
        providers = [dict(name='B', amount='1.75'), dict(name='A', amount='1.75')]
        data = dict(MANUAL, start='2024-02-29', end='2024-02-29', total='3.5075',
                    currency='GBP', providers=providers)
        result = analyze(data)
        self.assertEqual(result['days'], 1)
        self.assertEqual(result['providers'], providers[::-1])
        self.assertEqual(result['unallocated'], '0.0075')
        self.assertEqual(result['currency'], 'GBP')
        self.assertEqual(analyze(dict(data, total='3.5'))['unallocated'], '0')
        self.rejected(dict(data, total='3.499999999999'), 'exceeds')

    def test_manual_breakdown_shape_and_limit(self):
        provider = dict(name='Blue', amount='1')
        for bad in (None, {}, [None], [dict(provider, name='')], [dict(provider, memo='HiddenDetail')],
                    [provider, dict(provider, name='blue')], [dict(provider, amount=1)], [{'name': 'Blue'}]):
            with self.subTest(bad=bad):
                self.rejected(dict(MANUAL, providers=bad))
        providers = [dict(name=f'A{i}', amount='1') for i in range(100)]
        self.assertEqual(len(analyze(dict(MANUAL, providers=providers))['providers']), 100)
        self.rejected(dict(MANUAL, providers=providers + [provider]), '100')
        self.rejected(upload(HEADER + ''.join(FIRST.replace('One', f'A{i}') for i in range(101))), '100')

    def test_closed_dates_are_inclusive_and_utc(self):
        with patch('opportunities.intake.utc', return_value=datetime(2025, 3, 1, tzinfo=timezone.utc)):
            self.assertEqual(analyze(MANUAL)['days'], 28)
            for bad in ('2025-03-01', '2025-03-02', '2025-02-29', '20250210',
                        '2025-W05-1', '2025-02-01T00:00:00', '', 'HiddenDetail'):
                with self.subTest(bad=bad):
                    self.rejected(dict(MANUAL, end=bad))
                    self.rejected(upload(HEADER + FIRST.replace('2025-02-10', bad)))
                    self.rejected(upload(f'date,credits\n{bad},1'))
            self.rejected(dict(MANUAL, end='2025-01-31'), 'end date')

    def test_precise_large_charges_and_normalized_duplicates(self):
        row = '2024-12-31,Oak,999999999999999.999999999999,EUR\n'
        result = analyze(upload(HEADER + row + row.replace('Oak', 'Elm'), budget='1'))
        self.assertEqual(result['total'], '1999999999999999.999999999998')
        self.assertEqual(result['difference'], '1999999999999998.999999999998')
        self.rejected(upload(HEADER + FIRST + FIRST.replace('440', '440.00')), 'Duplicate')
        self.rejected(upload(HEADER + FIRST + FIRST.replace('One', 'one')), 'capitalization')
        self.rejected(upload(HEADER + FIRST + SECOND.replace('USD', 'EUR')), 'currencies')
        combined = analyze(upload(HEADER + FIRST + FIRST.replace('440', '0.005')))
        self.assertEqual(combined['providers'], [dict(name='One', amount='440.005')])
        self.assertEqual(combined['days'], 1)
        self.assertEqual(combined['count'], 2)

    def test_bounded_plain_decimals_in_every_input(self):
        for bad in ('', ' ', '01', '-1', '+2', '1e+900000000', 'NaN', 'Infinity', '1.2.3',
                    '$40', '1,000', '0.0000000000001', '1000000000000000', 'HiddenDetail'):
            with self.subTest(bad=bad):
                self.rejected(dict(MANUAL, total=bad))
                if bad:
                    self.rejected(dict(MANUAL, budget=bad))
                self.rejected(upload(HEADER + FIRST.replace('440', f'"{bad}"')))
                self.rejected(upload(f'date,credits\n2024-01-01,"{bad}"'))
        for invalid in (None, True, 1, 12.3, {}, []):
            for key in ('total', 'budget', 'currency', 'start', 'end'):
                self.rejected(dict(MANUAL, **{key: invalid}))

    def test_alias_currency_and_field_privacy(self):
        for name in ('HiddenDetail@example.invalid', 'sk-HiddenDetail', 'Bearer HiddenDetail',
                     '=HiddenDetail', 'HiddenDetail\t', 'HiddenDetail' * 6, '<HiddenDetail>', 'A  B'):
            self.rejected(upload(HEADER + FIRST + SECOND.replace('Two', name)), 'Row 2')
            self.rejected(dict(MANUAL, providers=[dict(name=name, amount='1')]))
        for unit in ('usd', 'US', 'USDX', '€', 'HiddenDetail', 'US0'):
            self.rejected(upload(HEADER + FIRST.replace('USD', unit)))
            self.rejected(dict(MANUAL, currency=unit))
        for request in (None, [], 'HiddenDetail', {}, {'kind': 'bad'}, dict(MANUAL, prompt='HiddenDetail'),
                        upload(HEADER + FIRST, path='HiddenDetail'), upload(None)):
            self.rejected(request)

    def test_downloadable_template_and_reordered_aliases(self):
        raw = (ROOT / 'web/inbox/charges.csv').read_text(encoding='utf-8')
        result = analyze(upload(raw))
        self.assertEqual(result['total'], '247.75')
        self.assertEqual(result['count'], 3)
        self.assertEqual(result['providers'], [dict(name='Provider A', amount='152.75'),
                                               dict(name='Provider B', amount='95')])
        for provider, day, amount in [('Vendor', 'Charge_Date', 'COST'),
                                      ('Provider Name', ' Service-date ', 'Charge')]:
            raw = f'\ufeffCurrency code,{provider},{day},{amount}\r\n"USD","One","2025-02-10",440'
            self.assertEqual(analyze(upload(raw)), analyze(upload(HEADER + FIRST)))

    def test_mapping_by_position_never_reflects_headers_or_values(self):
        raw = 'When,HiddenDetail,Amount,CCY\n' + FIRST
        prompt = analyze(upload(raw))
        self.assertEqual(prompt['columns'], ['Column A', 'Column B', 'Column C', 'Column D'])
        self.assertEqual(prompt['mapping'], dict(date='', provider='', amount='2', currency=''))
        for private in ('HiddenDetail', 'When', 'One', '440'):
            self.assertNotIn(private, json.dumps(prompt))
        self.assertEqual(analyze(upload(raw, mapping=MAPPING)), analyze(upload(HEADER + FIRST)))
        for bad in (None, [], {}, dict(MAPPING, date=0), dict(MAPPING, date=[]),
                    dict(MAPPING, extra='HiddenDetail'), dict(MAPPING, date='4'),
                    dict(MAPPING, amount='1'), dict(MAPPING, amount='0', date='2')):
            self.rejected(upload(raw, mapping=bad))
        self.rejected(upload(raw + 'extra,field\n'))

    def test_ambiguous_or_non_charge_fields_cannot_be_mapped(self):
        for field in ('amount', 'AMOUNT', 'cost', 'credits', 'input_tokens', 'units', 'unit price',
                      'cost_cents', 'employee', 'prompt', 'message', 'email', 'API key', 'account_id', 'Full Name'):
            raw = HEADER.replace('provider', field) + FIRST
            self.rejected(upload(raw))
            self.rejected(upload(raw, mapping=MAPPING))
        self.rejected(upload(FIRST + SECOND), 'header')
        self.rejected(upload(HEADER.replace('currency', 'currency,notes') + FIRST))
        self.rejected(upload('date,credits,currency\n2025-01-01,1,USD\n'))
        self.rejected(upload('date,tokens\n2025-01-01,1\n'))

    def test_bad_csv_and_limits(self):
        for raw in ('', HEADER, 'date,credits\n', 'when,who,cost,ccy\n', '\n' + HEADER + FIRST,
                    HEADER + FIRST + '\n', HEADER + '2025-02-01,A,1,USD,HiddenDetail',
                    HEADER + '2025-02-01,A,1', HEADER + '"HiddenDetail',
                    HEADER + FIRST.replace('One', '"Hidden\nDetail"'), ',' * 513,
                    HEADER + FIRST + '\x00', HEADER + FIRST + '\ud800', HEADER + FIRST + '\ufffd'):
            self.rejected(upload(raw))
        with patch('opportunities.intake.MAX_BYTES', len(HEADER + FIRST) + 1):
            self.rejected(upload('\ufeff' + HEADER + FIRST), 'bytes')
        with patch('opportunities.intake.MAX_ROWS', 1):
            self.rejected(upload(HEADER + FIRST + SECOND), 'rows')
            self.rejected(upload('date,credits\n2025-01-01,0\n2025-01-02,1'), 'rows')

    def test_credit_engine_exact_totals_never_supply_a_price(self):
        raw = (ROOT / 'examples/daily-credits.csv').read_text(encoding='utf-8')
        with patch('forecast.validate_days', wraps=forecast.validate_days) as engine:
            result = analyze(upload(raw))
            engine.assert_called_once()
        self.assertEqual(result, dict(kind='credits', start='2025-04-01', end='2025-04-15',
                                      count=15, days=15, total='5685'))
        swapped = 'credits,date\n0,2024-02-29\n0.000000000001,2024-02-28\n4.25,2024-03-01\n'
        self.assertEqual(analyze(upload(swapped))['total'], '4.250000000001')
        self.rejected(upload(raw, budget='0'))
        self.rejected(upload(raw, mapping=MAPPING))

    def test_credits_require_each_day_once(self):
        first = 'date,credits\n2024-01-01,0\n'
        for day in ('2024-01-01', '2024-01-03'):
            result = analyze(upload(first + day + ',3'))
            self.assertIn('missing or duplicate', result['hint'])
            self.assertNotIn('2024', result['hint'])
