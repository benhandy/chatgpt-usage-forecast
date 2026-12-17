"""Exact counts and tie ordering when a whole branch can miss the target."""
from math import comb
import unittest

from opportunities.fixtures import demo
from opportunities.portfolio import solve
from opportunities.service import book


def basket(**copies):
    data = demo()
    originals = {row['id']: row for row in data['evidence']['rows']}
    rows, terms = [], {}
    for name, count in copies.items():
        for i in range(count):
            key = f'{name}-{i:02}'
            rows.append(dict(originals[name], id=key, account=key))
            terms[key] = dict(data['terms'][name])
    data['evidence'].update(rows=rows, statement=str(sum(int(row['amount']) for row in rows)))
    data['terms'] = terms
    return data


def target(view, gap, ceiling=None):
    return dict(budget=view['amount']-gap, reserve=0, ceiling=ceiling, exclude=[])


class PortfolioBounds(unittest.TestCase):
    def test_near_maximum_preserves_multinomial_weights_and_exact_fit(self):
        view = book(basket(triage=20, digest=20, extract=20), '2025-07-01')
        # The maximum is 20 * ($492 + $124 + $245). The only way to give
        # up at most $85 is to use clean alone on one extraction account.
        result = solve(view, target(view, 17_135_000_000))
        self.assertEqual(result['states'], 21*21*comb(23, 3))
        self.assertEqual(result['feasible'], str(2**80))
        self.assertEqual(result['fits'], 21)
        self.assertEqual(result['bestSlowHeadroom'], -5_420_600_000)
        fewest = result['plans']['fewest']
        self.assertEqual(fewest['headroom'], 0)
        self.assertEqual([p['id'] for p in fewest['items'] if p['id'].startswith('extract')
                          and p['action'] == 'clean'], ['extract-19'])
        self.assertEqual(result['plans']['alternative']['net'], 17_220_000_000)

    def test_highest_net_does_not_require_highest_fee(self):
        data = basket(triage=1, digest=1, extract=1)
        data['terms']['extract-00']['routeFee'] = 190_000_000
        view = book(data, '2025-07-01')
        # Any extraction route breaches both caps. The three other changes
        # cost $100, $20 and $20. Only the full set can meet the target.
        for cap, feasible, fits in [(140_000_000, 8, 1), (139_999_999, 7, 0)]:
            result = solve(view, target(view, 776_000_000, cap))
            self.assertEqual((result['feasible'], result['fits']), (feasible, fits))

    def test_non_fit_can_win_downside_on_fewer_changes(self):
        data = basket(triage=1, digest=19)
        data['terms']['triage-00']['routeFee'] = 444_000_000
        view = book(data, '2025-07-01')
        # Triage adds $148 centrally but zero in the binding slow test.
        # Skipping it ties the best worst case with one fewer change.
        result = solve(view, target(view, 2_504_000_000))
        self.assertEqual(result['fits'], 1)
        downside = result['plans']['downside']
        self.assertEqual(downside['worstHeadroom'], -832_000_000)
        self.assertEqual([p['id'] for p in downside['items']], [f'digest-{i:02}' for i in range(19)])
