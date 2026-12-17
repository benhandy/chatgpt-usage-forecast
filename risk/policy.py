"""Decision functions consume only the published snapshot."""
from fractions import Fraction as F

from decisions.optimizer import allocation, rank
from lab.evidence import rate_at
from lab.forecasting import metered
from lab.policy import CAPS, opportunities, recommend


def buffer(menu, target):
    """Apply the incumbent ranking to a 5% smaller budget."""
    if not menu['choices']:
        return None
    reduced = target * 95 // 100
    return min((dict(p, gap=max(0, p['cost'] - reduced)) for p in menu['choices']),
               key=rank)['key']


def stress(view, row):
    """Reprice only the remaining days. Keep recorded units and the action fixed."""
    cfg = view['controls']
    week = view['days'][-7:]
    past = sum(map(metered, view['days']))
    weights = [rate_at(view, i) for i in range(view['cutoff'] + 1, view['length'] + 1)]
    actions = row['actions']
    route = 'Swift' if 'Swift' in actions else None
    retries = F(sum(r['retries'] for r in week) * 5 * cfg['demand'], 700)

    def bill(demand=100, tariff=100, adoption=100, lag=0, pause=False, retry=False):
        settings = dict(cfg, demand=F(cfg['demand'] * demand, 100))
        mix, pace = opportunities(dict(view, controls=settings))
        survivors, skip, share, dup, _ = allocation(
            mix, F(cfg['rollout'] * adoption, 10000), actions, route, {'Swift': 3}, CAPS)
        cleaning = dup * skip * 8
        routing = sum(q * (rate - 3) * share for _, q, rate, ok in survivors if ok)
        active = weights[cfg['approval'] + lag:]
        routable = active[(len(active)+3)//4:] if pause else active
        full = sum(weights) * (pace + (retries if retry else 0))
        reduced = full - cleaning * sum(active) - routing * sum(routable)
        units = past + round(F(reduced * tariff, 10000))
        return view['contract'].bill(units, view['carry']) + (row['fee'] if active else 0)

    return {
        'Central': bill(),
        'Demand': bill(demand=110),
        'Price': bill(tariff=115),
        'Adoption': bill(adoption=75),
        'Delay': bill(lag=1),
        'Retries': bill(retry=True),
        'Quality pause': bill(pause=True),
        'Late rollout': bill(adoption=75, lag=1),
    }


def assess(view, menu=None):
    menu = recommend(view) if menu is None else menu
    target = view['contract'].budget
    if not menu['choices']:
        return dict(target=target, status='unsupported', incumbent=None, pick=None,
                    headroom=None, minimumResidual=None, worst=None, driver=None, scenarios={})
    # Never propose a nominal loss merely to buy protection in a stress scenario.
    candidates = [p for p in menu['choices']
                  if p['key'] == 'hold' or p['cost'] < menu['forecast']]
    scenarios = {p['key']: stress(view, p) for p in candidates}

    def objective(plan):
        peak = max(scenarios[plan['key']].values())
        return max(0, peak - target), rank(plan)

    best = min(candidates, key=objective)
    costs = scenarios[best['key']]
    worst = max(costs.values())
    status = ('robust' if worst <= target else
              'fragile' if min(p['cost'] for p in candidates) <= target else 'infeasible')
    return dict(target=target, status=status, incumbent=menu['pick'], pick=best['key'],
                headroom=target-best['cost'], minimumResidual=max(0, worst-target),
                worst=worst, driver=max(costs, key=costs.get), scenarios=costs)
