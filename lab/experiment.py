"""Paired annual paths and isolated forks. No overlapping counterfactuals in annual sums."""
from .world import history, DEFAULT
from .evidence import snapshot
from .policy import recommend, decide, POLICIES
from .settlement import settle
from .scoring import score


def fork(world, carry, cfg, key, cutoff, future=(), delay=0, detail=False):
    result = settle(world, carry, cfg, key, cutoff, delay, detail)
    horizon = result['cost']
    pool = result['carry']
    for later in future:
        close = settle(later,pool,DEFAULT)
        horizon += close['cost']
        pool = close['carry']
    result['horizon'] = horizon
    return result


def cycle(world, incoming, cfg, future=(), strategies=POLICIES):
    untouched = incoming['None']
    actual, stats, origins = score(world,untouched,cfg)
    goal = world['terms'].budget*cfg['budget']//100
    cache = {}

    def options(day, carry):
        k = (day,carry)
        if k not in cache:
            cache[k] = recommend(snapshot(world,day,carry,cfg))
        return cache[k]

    paths = {'None':actual}
    for strategy in strategies:
        prior = False
        carry = incoming[strategy]
        blocked = skipped = 0
        choice, when = 'hold', None
        for day in origins:
            result = options(day,carry)
            decision = decide(strategy,result,goal,prior)
            skipped += decision is None
            blocked += bool(result['blocked'] and decision is not None)
            if decision and decision!='hold':
                choice, when = decision, day
                break
            prior = result['pick'] not in (None,'hold')
        realized = settle(world,carry,cfg,choice,when or 0)
        paths[strategy] = dict(realized,key=choice,day=when,abstentions=skipped,restricted=blocked)
    # Fixed prefix with the incumbent's actual incoming balance. If it never acts,
    # inspect the available cutoff nearest a week before close.
    incumbent = paths['Incumbent']
    balance = incoming['Incumbent']
    eligible = [d for d in origins if options(d,balance)['pick'] is not None]
    day = incumbent['day'] or min(eligible or [7],key=lambda d:abs(len(world['truth'])-7-d))
    key = incumbent['key']
    def outcome(k, lag=0):
        return fork(world,balance,cfg,k,day,future,lag)['horizon']
    base, chosen = outcome('hold'), outcome(key)
    menu = options(day,balance)['choices']
    prices = {p['key']:outcome(p['key']) for p in menu}
    prices['hold'] = base
    best = min(prices,key=prices.get)
    return dict(month=world['month'], goal=goal, paths=paths, forecasts=stats,
                cutoff=day, balance=balance, covered=bool(eligible), alternative=best,
                benefit=base-chosen, regret=chosen-prices[best],
                avoidable=max(0,base-goal-sum(w['terms'].budget for w in future))
                          - max(0,prices[best]-goal-sum(w['terms'].budget for w in future)),
                delay={str(i):outcome(key,i)-chosen for i in (0,1,3,7)},
                reduced=actual['exposure']-incumbent['exposure'])


def business(seed, company, strategies=POLICIES):
    worlds = [history(seed,company,m) for m in range(1,13)]
    balances = {k:0 for k in ('None',*strategies)}
    rows = []
    for i, world in enumerate(worlds):
        tail = worlds[i+1:i+3-i%3] if world['terms'].quarterly else []
        row = cycle(world,balances,DEFAULT,tail,strategies)
        balances = {k:v['carry'] for k,v in row['paths'].items()}
        rows.append(dict(row, company=company, seed=seed))
    return rows


def year(seed, companies=range(6)):
    return [row for company in companies for row in business(seed,company)]
