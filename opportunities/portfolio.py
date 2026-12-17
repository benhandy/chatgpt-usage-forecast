"""Exact local replay across independently billed workflow records.

The caller provides a fresh service.book, never a browser-supplied list of prices.
All money uses integer millionths of USD. Frozen inputs stay read-only.
"""
from itertools import product
from math import prod

from evidence.ingest import check
from .engine import sensitivity

VERSION = 'portfolio-1'
LIMIT = 65_536
MAX = 2**53 - 1


def validate(view, settings):
    check(isinstance(settings, dict)
          and settings.keys() == {'budget', 'reserve', 'ceiling', 'exclude'})
    for key in ('budget', 'reserve', 'ceiling'):
        n = settings[key]
        if n is None and key == 'ceiling':
            continue
        check(type(n) is int and 0 <= n <= MAX, 'Check budget, reserve and fee ceiling.')
    ids = settings['exclude']
    check(isinstance(ids, list) and len(ids) <= len(view['rows'])
          and all(isinstance(k, str) for k in ids)
          and len(set(ids)) == len(ids) and set(ids) <= {r['id'] for r in view['rows']},
          'Check excluded records.')
    return set(ids)


def exact(n):
    check(abs(n) <= MAX, 'Portfolio exceeds exact display precision.')
    return n


def count(n):
    return n if n <= MAX else str(n)


def summarize(items, costs, total, gap):
    fee, net, *stress = costs
    headroom = net - gap
    worst = min(stress)
    return dict(items=list(items), net=net, fee=fee, gross=net+fee,
                bill=total-net, headroom=exact(headroom),
                breakpoint=exact(max(0,headroom+1)),
                stress=dict(zip(SCENARIOS, map(exact, stress))),
                worstHeadroom=exact(worst-gap), worstScenario=SCENARIOS[stress.index(worst)],
                **{k:sum(item[k] for item in items)
                   for k in ('protected','routed','skipped','fallbacks')})


SCENARIOS = ('Slower adoption', 'Two extra days', 'More fallbacks', 'Double setup')


def options(row):
    for plan in sorted(row['plans'], key=lambda p: p['action']):
        if plan['net'] <= 0:
            continue
        stress = sensitivity(row, row['assumptions'], plan)
        check(stress.keys() == set(SCENARIOS), 'Review changed sensitivity definitions.')
        vector = (plan['fee'], plan['net'], *(stress[k] for k in SCENARIOS))
        yield dict(id=row['id'], protected=row['protected'], **plan), vector


def solve(view, constraints):
    """Rank feasible scenarios. Keep protected, blocked and excluded bills in total."""
    excluded = validate(view, constraints)
    rows = view['rows']
    total = view['amount']
    gap = exact(total - constraints['budget'] + constraints['reserve'])
    ceiling = constraints['ceiling']
    plans = dict(fewest=None, largest=None, downside=None, alternative=None)
    result = dict(version=VERSION, limit=LIMIT, required=max(0,gap), plans=plans,
                  complete=False, combinations=None, feasible=None, fits=None)
    if view['currency'] != 'USD' or not any(r['plans'] for r in rows):
        return dict(result, status='unsupported')

    active = sorted((r for r in rows if r['pick'] and r['id'] not in excluded),
                    key=lambda r:r['id'])
    if len(active) > 256:
        return dict(result, status='limited')
    choices = [[(None, (0,)*6), *options(r)] for r in active]
    size = prod(map(len,choices))
    result['combinations'] = count(size)
    if size > LIMIT:
        return dict(result, status='limited')

    feasible = fits = 0
    first = second = largest = downside = None
    for basket in product(*choices):
        items = tuple(item for item, _ in basket if item)
        costs = tuple(map(sum,zip(*(v for _,v in basket)))) if basket else (0,)*6
        fee, net, *stress = costs
        if ceiling is not None and fee > ceiling:
            continue
        feasible += 1
        candidate = (items,costs)
        if net >= gap:
            fits += 1
            priority = len(items), fee, -net
            if first is None or priority < first[0]:
                second = first
                first = priority, candidate
            elif second is None or priority < second[0]:
                second = priority, candidate

        benefit = -net, len(items), fee
        protection = max(0, gap - min(net,*stress)), len(items), fee, -net
        if largest is None or benefit < largest[0]:
            largest = benefit, candidate
        if downside is None or protection < downside[0]:
            downside = protection, candidate

    for name, winner in (('fewest', first or largest), ('alternative', second),
                         ('largest', largest), ('downside', downside)):
        if winner:
            plans[name] = summarize(*winner[1], total, gap)
    return dict(result, status='fit' if fits else 'infeasible', complete=True,
                feasible=count(feasible), fits=count(fits))
