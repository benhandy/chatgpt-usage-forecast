"""Bounded search for a common activation date. Project in integer US cents."""
from fractions import Fraction as F
from itertools import combinations, accumulate

from .analysis import integer, check
from .fixtures import COHORTS
from .quality import evaluations

# Capacity is calls per day. Burden is ordinal, used only as a tie breaker.
POLICY = {
    'skip': dict(label='Suppress duplicate calls', capacity=2000, burden=1, fee=0, earliest=21),
    'Swift': dict(label='Route triage to Swift', capacity=4000, burden=2, fee=0, earliest=21),
    'Lite': dict(label='Route triage to Lite', capacity=4000, burden=2, fee=0, earliest=21),
}


def settings(source, through, options):
    cfg = dict(goal=source['budget'], start=min(through+1, 30), demand=100, rollout=100,
               protect='None', actions=None)
    check(isinstance(options, dict) and options.keys() <= cfg.keys())
    cfg.update(options)
    check(integer(cfg['goal'], 1) and integer(cfg['start'], min(through+1, 30), 30)
          and integer(cfg['demand'], 50, 150) and integer(cfg['rollout'], 0, 100)
          and cfg['protect'] in ('None', 'Triage', 'Indexing'), 'Check budget, start and percentages.')
    actions = cfg['actions']
    if actions is not None:
        check(isinstance(actions, list) and len(actions) <= 2 and all(a in POLICY for a in actions)
              and len(set(actions)) == len(actions), 'Check the action selection.')
    return cfg


def reprice(days, cfg, actions, rates):
    """Use last seven observed days as a basket. Apply capacity pro rata across that basket."""
    demand = F(cfg['demand'], 100*len(days))
    adoption = F(cfg['rollout'], 100)
    rows = []
    route = next((a for a in actions if a != 'skip'), None)
    for day in days:
        for group, calls, price in zip(COHORTS, day['calls'], day['rates']):
            eligible = group[-2] != cfg['protect']
            rows.append((group[0], calls*demand, price,
                         eligible and 'Duplicate' in group[-1],
                         eligible and 'evaluated' in group[-1].lower()))
    redundant = sum(q for _, q, _, dup, _ in rows if dup)
    skip = min(adoption, F(POLICY['skip']['capacity'], redundant)) if redundant and 'skip' in actions else 0
    survivors = [(key, q*(1-skip if dup else 1), price, ok)
                 for key, q, price, dup, ok in rows]
    eligible = sum(q for _, q, price, ok in survivors if ok and route and price > rates[route])
    share = min(adoption, F(POLICY[route]['capacity'], eligible)) if eligible else 0
    amounts = {g[0]: 0 for g in COHORTS}
    for key, q, price, ok in survivors:
        reduction = max(0, price-rates[route])*share if ok and route else 0
        amounts[key] += q*(price-reduction)
    # Largest remainders distribute daily cents once and preserve the aggregate.
    rounded = {key: int(v) for key, v in amounts.items()}
    total = round(sum(amounts.values()))
    for key in sorted(amounts, key=lambda k: rounded[k]-amounts[k])[:total-sum(rounded.values())]:
        rounded[key] += 1
    return dict(pace=total, byId=rounded, skipped=float(round(redundant*skip, 2)),
                routed=float(round(eligible*share, 2)))
