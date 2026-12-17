"""Bounded search for a common activation date. Project in integer US cents."""
from fractions import Fraction as F
from itertools import combinations, accumulate

from .analysis import integer, check
from .fixtures import COHORTS
from .quality import evaluations

# Stable cohort IDs carry the attested eligibility. Changing display labels
# cannot make a required retry, customer response or unknown key eligible.
DUPLICATES = frozenset(('repeat', 'echo'))
QUALIFIED = frozenset(('batch', 'repeat'))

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
        check(isinstance(actions, list) and len(actions) <= 2 and
              all(isinstance(a, str) and a in POLICY for a in actions) and
              len(set(actions)-{'skip'}) <= 1
              and len(set(actions)) == len(actions), 'Check the action selection.')
    return cfg


def rank(p):
    """Compare any settlement menu with the June objective and deterministic ties."""
    return p['gap'], len(p['actions']), p['burden'], p['cost'], p['actions']


def calendar_cost(normal, reduction, fee, start, last):
    return normal if start > last else normal - reduction*(last+1-start) + fee


def allocation(rows, adoption, actions, route, rates, limits):
    """Price suppression first, then route only surviving eligible calls."""
    redundant = sum(q for _, q, _, dup, _ in rows if dup)
    skip = min(adoption, F(limits['skip'], redundant)) if redundant and 'skip' in actions else 0
    survivors = [(key, q*(1-skip if dup else 1), price, ok)
                 for key, q, price, dup, ok in rows]
    eligible = sum(q for _, q, price, ok in survivors if ok and route and price > rates[route])
    share = min(adoption, F(limits[route], eligible)) if eligible else 0
    return survivors, skip, share, redundant, eligible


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
                         eligible and group[0] in DUPLICATES,
                         eligible and group[0] in QUALIFIED))
    limits = {name: action['capacity'] for name, action in POLICY.items()}
    survivors, skip, share, redundant, eligible = allocation(rows, adoption, actions, route, rates, limits)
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


def search(source, metrics, case, options):
    through, spent = metrics['through'], metrics['spend']
    check(metrics['complete'] and case != 'Stale' and through < 30, 'No current forecast.')
    cfg = settings(source, through, options)
    start, goal = cfg['start'], cfg['goal']
    days = source['days'][-7:]
    tests = evaluations(case)
    rates = {test['model']: test['rate'] for test in tests}
    base = reprice(days, cfg, [], rates)
    normal = spent + base['pace']*(30-through)
    path = list(accumulate(metrics['daily']))
    unchanged = path + [spent + base['pace']*i for i in range(1, 31-through)]
    choices, rejected = [], {}
    for count in range(3):
        for actions in combinations(POLICY, count):
            if count == 2 and 'skip' not in actions:
                continue
            reasons = [r for t in tests if t['model'] in actions for r in t['reasons']]
            profile = reprice(days, cfg, actions, rates)
            if ('skip' in actions and not profile['skipped'] or
                    any(a in rates for a in actions) and not profile['routed']):
                reasons.append('No eligible volume')
            if any(POLICY[a]['earliest'] > start for a in actions):
                reasons.append('Too early')
            if reasons:
                if count == 1:
                    rejected[actions[0]] = reasons
                continue
            fee = sum(POLICY[a]['fee'] for a in actions)
            burden = sum(POLICY[a]['burden'] for a in actions)
            reduction = base['pace']-profile['pace']
            def total(d):
                return calendar_cost(normal, reduction, fee, d, 30)
            cost = total(start)
            latest = max((d for d in range(through+1, 31) if total(d) <= goal and
                          all(POLICY[a]['earliest'] <= d for a in actions)), default=None)
            choices.append(dict(profile, actions=list(actions), cost=cost, fee=fee, burden=burden,
                                gap=max(0, cost-goal), reduction=reduction, latest=latest,
                                delay=total(start+1)-cost if start < 30 else normal-cost))
    choices.sort(key=rank)
    best = choices[0]
    selected = next((p for p in choices if cfg['actions'] is not None and
                     set(p['actions']) == set(cfg['actions'])), best)
    single = {p['actions'][0]: p['reduction'] for p in choices if len(p['actions']) == 1}
    for p in choices:
        p['overlap'] = sum(single[a] for a in p['actions'])-p['reduction']
    plan = [v if i < start else v-selected['reduction']*(i-start+1)+selected['fee']
            for i, v in enumerate(unchanged, 1)]
    # Keep the selected actions fixed to isolate the marginal effect of waiting.
    calendar = []
    earliest = max([through+1] + [POLICY[a]['earliest'] for a in selected['actions']])
    for day in range(earliest, 31):
        cost = calendar_cost(normal, selected['reduction'], selected['fee'], day, 30)
        calendar.append(dict(day=day, cost=cost, gap=max(0, cost-goal), delta=cost-selected['cost']))
    return dict(calendar=calendar, cfg=cfg, normal=normal, base=base, best=best, current=selected, choices=choices,
                rejected=rejected, unchanged=unchanged, path=plan, tests=tests, policies=POLICY,
                safe=max(0, (goal-spent)//(30-through)),
                crossing=next((i for i, v in enumerate(unchanged, 1) if v > goal), None),
                changed=cfg['actions'] is not None and set(cfg['actions']) != set(selected['actions']))


def sensitivity(source, metrics, case, options, low, high):
    """Re-solve each demand case from scratch at the same activation and rollout."""
    central = settings(source, metrics['through'], options)['demand']
    check(integer(low, 50, central) and integer(high, central, 150) and low < high,
          'Choose a lower and higher demand around the current assumption (50–150%).')
    results = []
    for demand in [low, central, high]:
        model = search(source, metrics, case, dict(options, demand=demand, actions=None))
        plan = model['best']
        results.append(dict(demand=demand, baseline=model['normal'], actions=plan['actions'],
                            cost=plan['cost'], gap=plan['gap'], latest=plan['latest']))
    return results
