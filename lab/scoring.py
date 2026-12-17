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


def summary(rows):
    from statistics import median
    from .policy import POLICIES
    forecasts_by_method = {}
    for method in METHODS:
        stats = [r['forecasts'][method] for r in rows]
        episodes = [s['episode'] for s in stats]
        names = ('tp','fp','tn','fn')
        lead = [s['lead'] for s in stats if s['lead'] is not None]
        horizons = {}
        for h in HORIZONS:
            pairs = [(s['horizons'][str(h)],r['paths']['None']['cost']) for s,r in zip(stats,rows)
                     if s['horizons'][str(h)] is not None]
            horizons[str(h)] = errors(pairs)
        forecasts_by_method[method] = dict(
            horizons=horizons,
            daily=confusion(*(sum(s[k] for s in stats) for k in names)),
            cycles=confusion(*(episodes.count(k) for k in names)),
            uncovered=episodes.count('uncovered'), abstain=sum(s['abstain'] for s in stats),
            unavailable=sum(s['unavailable'] for s in stats),
            lead=median(lead) if lead else None, actionable=sum(
                s['actionable'] is not None and s['actionable']>=0 for s in stats))
    policies = {}
    for policy in ('None',*POLICIES):
        paths = [r['paths'][policy] for r in rows]
        sums = {k:sum(p[k] for p in paths) for k in
                ('cost','fee','billed','exposure','outcomes','lost','routed','skipped','blockedDays')}
        benefit = sum(r['paths']['None']['cost']-p['cost'] for r,p in zip(rows,paths))
        by_company = []
        for c in sorted({r['company'] for r in rows}):
            cohort=[r['paths'] for r in rows if r['company']==c]
            base=sum(p['None']['cost'] for p in cohort)
            if base:
                by_company.append(1-sum(p[policy]['cost'] for p in cohort)/base)
        policies[policy] = dict(sums, benefit=benefit, equalCompany=sum(by_company)/len(by_company) if by_company else None,
            changes=sum(bool(p.get('day')) for p in paths), abstain=sum(p.get('abstentions',0) for p in paths),
            cpu=sums['cost']/sums['outcomes'] if sums['outcomes'] else None)
    def ref(r):
        return [r[k] for k in ('seed','company','month')]
    valid = [r for r in rows if r['covered']]
    benefits = sorted(r['benefit'] for r in valid)
    extremes = {label:ref(max(valid,key=lambda r:sign*r[k])) for label,k,sign in (
        ('win','benefit',1), ('harm','benefit',-1), ('regret','regret',1))} if valid else {}
    return dict(n=len(rows), covered=len(valid), policies=policies, forecasts=forecasts_by_method,
                extremes=extremes, losses=sum(b<0 for b in benefits),
                missed=sum(r['regret']>0 and r['paths']['Incumbent']['key']=='hold' for r in valid),
                median=median(benefits) if valid else None, p05=benefits[(len(valid)-1)//20] if valid else None,
                p95=benefits[(len(valid)-1)*19//20] if valid else None)
