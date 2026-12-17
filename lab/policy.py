"""Ex ante choices. All amounts are integer cents, all dates are inclusive UTC days."""
from fractions import Fraction as F
from decisions.optimizer import allocation, rank
from .forecasting import base_units, metered
from .evidence import rate_at

MENU = {'hold': (), 'clean': ('skip',), 'route': ('Swift',), 'both': ('skip','Swift')}
FEES = {'skip': 6000, 'Swift': 14000}
CAPS = {'skip': 550, 'Swift': 1400}


def setup(actions, cfg):
    return sum(FEES[a] for a in actions)*cfg['fee']//100


def opportunities(view):
    """Return normalized seven-day rates for the shared allocation engine."""
    week = view['days'][-7:]
    scale = F(view['controls']['demand'],700)
    mix = []
    for key, rate, dup, qualified in (('duplicate',8,True,False), ('overlap',8,True,True),
                                      ('batch',8,False,True), ('batch',6,False,True)):
        n = sum(r[key] for r in week if key!='batch' or r['batchRate']==rate)
        mix.append((key,n*scale,rate,dup,qualified))
    return mix, sum(base_units(r) for r in week)*scale


def price(view):
    cfg, rows = view['controls'], view['days']
    if view['missing'] or len(rows)<7:
        return dict(choices=[], blocked=['Missing observations or insufficient history'])
    start = view['cutoff']+1+cfg['approval']
    terms = view['contract']
    used = sum(map(metered, rows))
    mix, pace = opportunities(view)
    rates = [rate_at(view,i) for i in range(view['cutoff']+1,view['length']+1)]
    remaining = sum(rates)
    active = sum(rates[cfg['approval']:])
    quality = min(r['quality'] for r in rows[-7:])
    latency = max(r['latency'] for r in rows[-7:])
    blocked, choices = [], []
    for key, actions in MENU.items():
        if actions and not active:
            blocked.append(key+' · approval after close')
            continue
        if 'Swift' in actions and (quality<cfg['floor'] or latency>450):
            blocked.append(key+' · quality or latency guard')
            continue
        route = 'Swift' if 'Swift' in actions else None
        survivors, skip, share, duplicates, eligible = allocation(
            mix, F(cfg['rollout'],100),actions,route,{'Swift':3},CAPS)
        if ('skip' in actions and not duplicates*skip) or (route and not eligible*share):
            blocked.append(key+' · no eligible traffic')
            continue
        reduction = duplicates*skip*8 + sum(q*(p-3)*share for _,q,p,ok in survivors if ok)
        fee = setup(actions,cfg)
        def cost(weight):
            q = used+round((pace*remaining-reduction*weight)/100)
            return terms.bill(q,view['carry']) + (fee if weight else 0)
        total = cost(active)
        choices.append(dict(key=key, actions=list(actions), cost=total, fee=fee,
                            gap=max(0,total-terms.budget), burden=sum(1 if x=='skip' else 2 for x in actions),
                            tomorrow=cost(sum(rates[cfg['approval']+1:])),
                            skipped=round(duplicates*skip), routed=round(eligible*share)))
    return dict(choices=choices, blocked=blocked, start=start, quality=quality,
                latency=latency, forecast=choices[0]['cost'])


def recommend(view):
    menu = price(view)
    best = min(menu['choices'], key=rank, default=None)
    return dict(menu, pick=best['key'] if best else None)


POLICIES = ('Threshold', 'Incumbent', 'Confirmation')


def decide(strategy, result, budget, previous=False):
    """One decision per cycle. Threshold acts on any feasible duplicate mitigation at 105%."""
    if result['pick'] is None:
        return None
    if strategy == 'Threshold':
        return ('clean' if 100*result['forecast'] >= 105*budget
                and any(p['key']=='clean' for p in result['choices']) else 'hold')
    if strategy not in POLICIES:
        raise ValueError('Unknown policy')
    if strategy == 'Confirmation' and result['pick']!='hold' and not previous:
        if result['forecast']<=budget or not any(p['gap']==0 for p in result['choices']):
            return 'hold'
        if min(p['tomorrow'] for p in result['choices'])<=budget:
            return 'hold'
    return result['pick']
