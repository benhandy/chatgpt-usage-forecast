"""Independently reprice policy histories and check every held-out decision replay."""
import argparse
from pathlib import Path

from lab.protocol import digest, protocol, HELD_OUT
from lab.runner import read
from lab.replay import reveal
from lab.policy import POLICIES


def invoice(c, month, units, prior):
    # Independent integer-cent schedule, deliberately no call to Terms.bill().
    if c == 0:
        return units
    if c == 1:
        return 320000 + 6 * max(units - 340000, 0)
    if c == 2:
        return 10 * units - 4 * max(units - 220000, 0)
    if c == 3:
        return max(405000, units) - 2500 * (month == 6)
    if c == 4:
        end = max(0, prior + units - 970000)
        opening = max(0, prior - 970000)
        return 540000 * (month % 3 == 1) + 5 * (end - opening)
    if c == 5:
        return 120000 + 15000 * ((month - 1) // 3) + units
    raise ValueError('Unexpected company')


def verify(path):
    report = read(path)
    assert report['hash'] == digest(protocol()) and report['mode'] == 'full'
    rows = report['rows']
    assert [(r['seed'], r['company'], r['month']) for r in rows] == [
        (s, c, m) for s in HELD_OUT for c in range(6) for m in range(1, 13)]
    balances, costs = {}, {}
    for r in rows:
        seed, c, m = r['seed'], r['company'], r['month']
        assert r['balance'] == balances.get('Incumbent', 0)
        for k in ('None', *POLICIES):
            p = r['paths'][k]
            prior = balances.get(k, 0)
            assert p['billed'] == invoice(c, m, p['units'], prior)
            fee = {'hold': 0, 'clean': 6000, 'route': 14000, 'both': 20000}[p.get('key', 'hold')]
            assert p['fee'] == (fee if p['start'] else 0)
            assert p['cost'] == p['billed'] + p['fee']
            assert p['exposure'] == max(0, p['cost'] - r['goal'])
            assert p['outcomes'] == r['paths']['None']['outcomes']
            assert p['quality'] is None or p['quality'] >= 95
            balances[k] = prior + p['units'] if c == 4 and m % 3 else 0
            assert p['carry'] == balances[k]
            costs[k] = costs.get(k, 0) + p['cost']
        case = reveal(seed, c, m, r['cutoff'], r['balance'])
        chosen = case['paths']['engine']['horizon']
        assert chosen - min(case['alternatives'].values()) == r['regret']
        assert case['paths']['none']['horizon'] - chosen == r['benefit']
        assert all(case['timing'][int(i)] == amount for i, amount in r['delay'].items())
        if m == 12 and c == 5:
            print('Verified', seed, flush=True)
    for k, total in costs.items():
        p = report['summary']['policies'][k]
        assert total == p['cost'] and costs['None'] - total == p['benefit']
    print(f'PASS · {len(rows)} replays, {len(rows)*len(costs)} independently repriced monthly bills')
    print('All-in USD cents', costs)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O to enable checks.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', nargs='?', type=Path, default=Path('private/stress/full/report.json'))
    verify(parser.parse_args().report)
