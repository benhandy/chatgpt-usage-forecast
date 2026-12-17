"""Each cycle has at most one warning episode per method, distinct from daily origins."""
from .evidence import snapshot
from .forecasting import forecasts, METHODS
from .settlement import settle

HORIZONS = (1,3,7,14)


def errors(pairs):
    deltas = sorted(f-a for f,a in pairs)
    n = len(deltas)
    total = sum(abs(a) for f,a in pairs)
    absolute = sum(map(abs,deltas))
    return dict(n=n, bias=sum(deltas)/n if n else None, mae=absolute/n if n else None,
                wape=absolute/total if total else None,
                p90=sorted(map(abs,deltas))[(9*n-1)//10] if n else None)


def confusion(tp,fp,tn,fn):
    return dict(tp=tp, fp=fp, tn=tn, fn=fn, precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/(tp+fn) if tp+fn else None, fpr=fp/(fp+tn) if fp+tn else None)


def score(world, carry, cfg):
    actual = settle(world,carry,cfg)
    goal = world['terms'].budget*cfg['budget']//100
    n = len(world['truth'])
    origins = {}
    for day in range(7,n):
        v = snapshot(world,day,carry,cfg)
        origins[day] = forecasts(v)
    result = {}
    for name in METHODS:
        eligible = [day for day in origins if not actual['crossing'] or day<actual['crossing']]
        valid = [d for d in eligible if name in origins[d]]
        alerts = [d for d in valid if origins[d][name]>goal]
        hit = actual['cost']>goal
        first = alerts[0] if alerts else None
        lead = actual['crossing']-first if hit and first else None
        outcome = ('tp' if hit else 'fp') if first else ('fn' if hit else 'tn') if valid else 'uncovered'
        signals = len(alerts)
        result[name] = dict(episode=outcome, first=first, lead=lead,
                            actionable=lead-cfg['approval']-1 if lead else None,
                            tp=signals*hit, fp=signals*(not hit), tn=(len(valid)-signals)*(not hit),
                            fn=(len(valid)-signals)*hit, abstain=len(eligible)-len(valid),
                            scheduled=len(origins), unavailable=sum(name not in x for x in origins.values()),
                            horizons={str(h):origins[n-h].get(name) for h in HORIZONS})
    return actual, result, origins
