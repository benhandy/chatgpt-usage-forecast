"""Pure as-of interface. Decision code never receives world state or event names."""
from dataclasses import replace
from .world import DEFAULT


def snapshot(world, cutoff, carry=0, controls=None):
    cfg = dict(DEFAULT, **(controls or {}))
    book = {}
    for r in world['stream']:
        i = r['day']
        if i <= cutoff and r['recorded']+cfg['lag'] <= cutoff:
            if i not in book or book[i]['revision'] < r['revision']:
                book[i] = r
    contract = world['terms']
    ceiling = contract.budget * cfg['budget']//100
    days = [book[i] for i in sorted(book) if i > 0]
    missing = [i for i in range(1,cutoff+1) if i not in book]
    return dict(contract=replace(contract,budget=ceiling), cutoff=cutoff, carry=carry,
                length=len(world['truth']), days=days, missing=missing, controls=cfg,
                history=[book[i] for i in sorted(book) if i<=0],
                schedule=[e for e in world['schedule'] if e['known']<=cutoff])


def rate_at(view, i):
    return max((e['rate'] for e in view['schedule'] if e['effective']<=i<=e['end']),default=100)
