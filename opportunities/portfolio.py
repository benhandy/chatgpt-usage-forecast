"""Exact local replay across independently billed workflow records.

The caller provides a fresh service.book, never a browser-supplied list of prices.
All money uses integer millionths of USD. Frozen inputs stay read-only.
"""
from math import comb, prod

from evidence.ingest import check
from .engine import sensitivity

VERSION = 'portfolio-1'
STRATEGIES = ('fewest', 'largest', 'downside', 'alternative', 'step')
LIMIT = 800_000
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
          and len(set(ids)) == len(ids)
          and (not ids or set(ids) <= {r['id'] for r in view['rows']}),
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


def distributions(n, vectors, allow_partial=None):
    """One exact score per assignment histogram and its multinomial weight."""
    def visit(index, left, costs, weight, counts):
        if allow_partial and not allow_partial(index, left, costs):
            return
        if index == len(vectors):
            yield (counts, weight, n-left, *costs)
            return
        for qty in range(left+1):
            total = tuple(a+qty*b for a,b in zip(costs, vectors[index]))
            yield from visit(index+1, left-qty, total, weight*comb(left,qty), counts+(qty,))
    yield from visit(0, n, (0,)*6, 1, ())


def expand(groups, assignment):
    """Choose the lexically first available records within each equivalent group."""
    items = []
    for records, counts in zip(groups, assignment):
        offset = 0
        for action,qty in enumerate(counts):
            items.extend(record[action] for record in records[offset:offset+qty])
            offset += qty
    return sorted(items, key=lambda item:item['id'])


def suffix_bounds(groups, records):
    """Independent maxima include holding. The reference is one attainable plan."""
    remaining = [(1, 0, 0, 0)] * (len(groups)+1)
    reference = (0,) * 6
    for i in reversed(range(len(groups))):
        vectors, n = groups[i], len(records[i])
        best = max(vectors, key=lambda v:v[1])
        reference = tuple(a+n*b for a,b in zip(reference, best))
        weight, fee, net, slow = remaining[i+1]
        remaining[i] = (weight * (1+len(vectors))**n,
                        fee + n*max(v[0] for v in vectors),
                        net + n*best[1],
                        slow + n*max(0, max(v[2] for v in vectors)))
    return remaining, reference


def next_step(groups, records, tables, first, largest, remaining):
    """Find the least setup that strictly improves on the fewest-change fit."""
    if first is None:
        return None
    floor = first[2][1]
    fee_limit, max_net = largest[2][:2]
    if max_net <= floor or fee_limit == 0:
        return None

    # At the largest winner's fee or above, that winner would also win here.
    # Search only lower fees. All fees are nonnegative integer micro-USD.
    fee_limit -= 1
    selected = [()] * len(groups)
    winner = None

    def visit(i, changed, fee, net, slow, delay, fallback, setup):
        nonlocal winner, fee_limit
        if net + remaining[i] <= floor:
            return
        if i == len(groups):
            rank = fee, -net, changed
            if winner is None or rank < winner[0]:
                winner = rank, tuple(selected), (fee, net, slow, delay, fallback, setup)
                fee_limit = fee  # Include ties for benefit and burden.
            return
        table = tables[i]
        if table is None:
            # Large groups stream their histograms. Bound unfinished assignments
            # too, before generating every count of every remaining action.
            vectors = groups[i]
            best = [max(v[1] for v in vectors[j:]) for j in range(len(vectors))] + [0]

            def can_improve(index, left, costs):
                return (fee + costs[0] <= fee_limit and
                        net + costs[1] + left*best[index] + remaining[i+1] > floor)

            table = distributions(len(records[i]), vectors, can_improve)
        for counts,_,n,f,a,b,c,d,e in table:
            if fee + f <= fee_limit:
                selected[i] = counts
                visit(i+1, changed+n, fee+f, net+a, slow+b, delay+c, fallback+d, setup+e)

    visit(0,0,0,0,0,0,0,0)
    return winner


def solve(view, constraints):
    """Rank feasible scenarios. Keep protected, blocked and excluded bills in total."""
    excluded = validate(view, constraints)
    rows = view['rows']
    total = view['amount']
    gap = exact(total - constraints['budget'] + constraints['reserve'])
    ceiling = constraints['ceiling']
    plans = dict.fromkeys(STRATEGIES)
    result = dict(version=VERSION, limit=LIMIT, required=max(0,gap), plans=plans,
                  complete=False, combinations=None, feasible=None, fits=None,
                  bestSlowHeadroom=None)
    if view['currency'] != 'USD' or not any(r['plans'] for r in rows):
        return dict(result, status='unsupported')

    active = sorted((r for r in rows if r['pick'] and r['id'] not in excluded),
                    key=lambda r:r['id'])
    if len(active) > 256:
        return dict(result, status='limited')
    # Collapse permutations only when every choice has the same fee, net and
    # full vector of stressed values. Identity, permissions and quality never move.
    buckets = {}
    for row in active:
        items, vectors = zip(*options(row))
        buckets.setdefault(vectors, []).append(items)
    result['combinations'] = count(prod((len(key)+1)**len(rows)
                                        for key,rows in buckets.items()))
    size = prod(comb(len(key)+len(rows), len(key)) for key,rows in buckets.items())
    result['states'] = size if size <= LIMIT else None
    if size > LIMIT:
        return dict(result, status='limited')

    # Limit peak memory when a single group contains many possible histograms.
    # Iterate small groups first, retaining only the prefix of the chosen plan.
    groups = sorted(buckets, key=lambda k:comb(len(k)+len(buckets[k]),len(k)))
    records = [buckets[key] for key in groups]
    tables = [tuple(distributions(len(group), key)) if len(group)<30 or len(key)==1
              else None for key, group in zip(groups,records)]
    remaining, reference = suffix_bounds(groups, records)
    reference_allowed = ceiling is None or reference[0] <= ceiling
    net_floor = min(gap, reference[1])
    slow_floor = min(gap, *reference[1:])
    feasible = fits = 0
    best_slow = 0  # Holding all work is always allowed.
    first = second = largest = downside = None
    selected = [()] * len(groups)

    def visit(i, weight, changed, fee, net, slow, delay, fallback, setup):
        nonlocal feasible, fits, first, second, largest, downside, best_slow
        if i < len(groups):
            # Count an entire branch only if every assignment is allowed, none
            # fits, and even its best net and slow rollout strictly lose to the
            # reference net and worst case. Keep ties in normal traversal order.
            ways, max_fee, max_net, max_slow = remaining[i]
            if (reference_allowed and (ceiling is None or fee + max_fee <= ceiling)
                    and net + max_net < net_floor and slow + max_slow < slow_floor):
                feasible += weight * ways
                best_slow = max(best_slow, slow + max_slow)
                return
            table = tables[i] or distributions(len(records[i]), groups[i])
            for counts,w,n,f,a,b,c,d,e in table:
                if ceiling is None or fee + f <= ceiling:
                    selected[i] = counts
                    visit(i+1, weight*w, changed+n, fee+f, net+a, slow+b,
                          delay+c, fallback+d, setup+e)
            return

        feasible += weight
        if slow > best_slow:
            best_slow = slow
        costs = fee, net, slow, delay, fallback, setup
        if net >= gap:
            fits += weight
            priority = changed, fee, -net
            if first is None or priority < first[0]:
                second = first
                first = priority, tuple(selected), costs
            elif priority != first[0] and (second is None or priority < second[0]):
                second = priority, tuple(selected), costs

        benefit = -net, changed, fee
        protection = max(0, gap - min(net,slow,delay,fallback,setup)), changed, fee, -net
        if largest is None or benefit < largest[0]:
            largest = benefit, tuple(selected), costs
        if downside is None or protection < downside[0]:
            downside = protection, tuple(selected), costs

    visit(0,1,0,0,0,0,0,0,0)
    step = next_step(groups, records, tables, first, largest, [b[2] for b in remaining])
    for name, winner in (('fewest', first or largest), ('alternative', second),
                         ('largest', largest), ('downside', downside), ('step', step)):
        if winner:
            plans[name] = summarize(expand(records,winner[1]), winner[2], total, gap)
    return dict(result, status='fit' if fits else 'infeasible', complete=True,
                feasible=count(feasible), fits=count(fits), bestSlowHeadroom=exact(best_slow-gap))
