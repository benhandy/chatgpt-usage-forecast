"""Run from the checkout root after risk_study.py --verify.

Read the recorded decisions and the public synthetic traffic generator. Recalculate
starts, eligible suppression and routing, guarded days, prices, opening balances,
target breaches, fixed cohorts and totals. No use of policy quote or settlement code.
"""
from pathlib import Path
from hashlib import sha256
from collections import defaultdict
import json
import sys

sys.path.insert(0, str(Path.cwd()))
from lab.world import generate
from verify_stress import invoice


def independent(world, index, month, recorded, balance):
    fees = {'clean': 6000, 'route': 14000, 'both': 20000, 'hold': 0}
    action = recorded['key']
    first = None
    if action != 'hold':
        requested = recorded['day']
        planned = requested + 2
        if planned <= len(world):
            expected = planned + world[planned-1]['slip']
            if expected <= len(world):
                first = expected
    assert recorded['start'] == first
    units = outcomes = guarded = 0
    quality = []
    for r in world:
        moved = skipped = shared = 0
        redundant = r['overlap'] + r['duplicate']
        if first and r['day'] >= first:
            share = 85 * r['adoption']
            spared = r['overlap']
            if action in ('clean', 'both'):
                skipped = min(550, share*redundant//10000)
                if redundant:
                    spared -= skipped*r['overlap']//redundant
            if action in ('route', 'both'):
                if r['quality'] < 95 or r['latency'] > 450:
                    guarded += 1
                else:
                    eligible = r['batch'] + spared
                    moved = min(1400, share*eligible//10000)
                    if moved:
                        quality.append(r['quality'])
                        shared = moved*spared//eligible
        normal = r['batchRate'] * r['batch'] + 8*redundant + 5*(r['protected']+r['retries'])
        reduction = skipped*8 + shared*5 + (moved-shared)*(r['batchRate']-3)
        units += ((normal-reduction)*r['rate'] + 50)//100
        outcomes += r['batch'] + r['protected']
    fee = fees[action] if first else 0
    assert recorded['balance'] == balance
    assert recorded['fee'] == fee
    assert recorded['outcomes'] == outcomes and recorded['lost'] == 0
    assert recorded['quality'] == min(quality, default=None)
    assert recorded['blockedDays'] == guarded
    charge = invoice(index, month, units, balance) + fee
    assert charge == recorded['cost']
    carry = units + balance if index == 4 and month % 3 else 0
    assert carry == recorded['carry']
    return charge, carry


def check():
    directory = Path('private/risk')
    rows = (directory/'rows.json').read_bytes()
    summary = json.loads((directory/'summary.json').read_bytes())
    assert summary['rowsHash'] == sha256(rows).hexdigest()
    assert summary['protocol'] == sha256((directory/'protocol.json').read_bytes()).hexdigest()
    cohorts = [(seed,c,m) for seed in range(814501,814521) for c in range(6) for m in range(1,13)]
    data = json.loads(rows)
    assert [(r['seed'],r['company'],r['month']) for r in data] == cohorts
    totals = {name: defaultdict(int, fits=0, misses=0, missExposure=0) for name in summary['policies']}
    assert len(totals) == 6
    balances = defaultdict(int)
    for row in data:
        s,c,m = row['seed'],row['company'],row['month']
        world = generate(s,c,m)
        assert world['terms'].budget == row['target']
        assert row['policies'].keys() == totals.keys()
        common = row['policies']['Incumbent']['projected']
        for name,t in totals.items():
            p = row['policies'][name]
            amount, balances[name] = independent(world['truth'], c, m, p, balances[name])
            excess = max(0,amount-row['target'])
            assert p['exposure'] == excess
            t['n'] += 1
            t['cost'] += amount
            t['exposure'] += excess
            t['fee'] += p['fee']
            t['outcomes'] += p['outcomes']
            t['requests'] += p['day'] is not None
            if common is not None and common <= row['target']:
                t['fixedN'] += 1
                t['fixedMisses'] += excess > 0
                t['fixedExposure'] += excess
            if p['projected'] is not None and p['projected'] <= row['target']:
                t['fits'] += 1
                t['misses'] += excess > 0
                t['missExposure'] += excess
    for name,t in totals.items():
        assert all(summary['policies'][name][k] == v for k,v in t.items())
        print(name, dict(t))
    print(f'PASS · {len(data)*len(totals):,} independently repriced paths across {len(data):,} months')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O to enable checks')
    check()
