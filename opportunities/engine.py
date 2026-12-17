"""Counterfactual replay of an attested independent contract. Money is in micro-USD."""
from datetime import date
from decisions.quality import compare
from lab.contracts import Terms


def price(row, t, action):
    clean = action in ('both', 'clean')
    route = action in ('both', 'route')
    factor = t['rollout'] * max(0, t.get('days', 30)-t['activationDays'])
    denominator = 100*t.get('days', 30)
    # One nested rollout cohort. An overlapping call can only be removed or routed.
    skipped = row['duplicates'] * factor // denominator if clean else 0
    overlap = row['overlap'] if clean else 0
    moved = (row['eligible']-overlap) * factor // denominator if route else 0
    fallback = (moved*t['fallbackBps']+9999)//10000
    calls = row['requests']
    units = t['baseUnits']*calls
    final = (calls-skipped-moved+fallback)*t['baseUnits'] + moved*t['candidateUnits']
    fee = t['routeFee']*bool(moved) + t['cleanFee']*bool(skipped)
    contract = Terms('independent','usage',0,rate=t['price'],pool=t['pool'],fixed=t['fixed'],
                     tier=t['tier'],tail=t['tail'],minimum=t['minimum'])
    before, after = contract.bill(units), contract.bill(final)
    return dict(action=action, before=before, after=after, fee=fee, net=before-after-fee,
                skipped=skipped, routed=moved, fallbacks=fallback, freed=units-final,
                breakEvenFee=before-after)


def quality(row,t,as_of):
    e=t['evaluation']
    def run(key,model):
        return dict(dataset=e['dataset'], evaluator=e['rubric'], workload=e['workflow'],model=model,
                    cases={p['id']:dict(passed=p[key],critical=p['critical'],ms=p[key+'Ms'] + (p['fallbackMs'] if key=='candidate' else 0))
                           for p in e['pairs']})
    q=compare(run('base',e['baseline']),run('candidate',e['candidate']))
    reasons=q['reasons']
    measured = sum(p['fallbackMs']>0 for p in e['pairs'])
    if measured * 10000 != t['fallbackBps'] * len(e['pairs']):
        reasons.append('Fallback rate differs from paired evidence')
    if e['baseline']!=row['model'] or e['workflow']!=row['workflow'] or e['candidate']==row['model']:
        reasons.append('Model or workflow mismatch')
    if t['region']!=e['region']:
        reasons.append('Residency mismatch')
    if not 0 <= (date.fromisoformat(as_of)-date.fromisoformat(e['tested'])).days <= 30:
        reasons.append('Evaluation outside 30-day window')
    if (q['base']-q['passed'])*100 > 2*q['count']:
        reasons.append('More than two percentage points lost')
    return {k:v for k,v in q.items() if k!='cases'}


def evaluate(row,t,as_of):
    q = quality(row,t,as_of) if t.get('evaluation') and t["evaluation"]["pairs"] else None
    reasons = list(q['reasons']) if q else ['No paired model evaluation']
    clean = row['duplicates'] and t['attested']
    route = row['eligible'] and not reasons
    plans = [price(row,t,'hold')]
    if clean:
        plans.append(price(row,t,'clean'))
    if route:
        plans.append(price(row,t,'route'))
        if clean and row['eligible']>row['overlap']:
            combined = price(row,t,'both')
            if combined['routed'] and combined['skipped']:
                plans.append(combined)
    best = max(plans,key=lambda p:p['net'])
    if best['net']<=0:
        reasons.append('No positive invoice benefit after fees' if len(plans)>1 else 'No eligible change')
    return dict(pick=best if best['net']>0 else None, plans=plans, quality=q, reasons=reasons)


def bridge(row, t, actual):
    # Laspeyres-style ordered bridge, leaving nonlinear contract effects visible.
    calls, old = row['requests'], t['priorCalls']
    rate, previous = t['price'], t['priorPrice']
    mix, initial = t['baseUnits'], t['priorBaseUnits']
    parts = dict(reference=old*previous*initial,
                 volume=(calls-old)*previous*initial,
                 price=calls*(rate-previous)*initial,
                 mix=calls*rate*(mix-initial))
    return dict(parts, residual=actual-sum(parts.values()))


def slower_rollout(t):
    return dict(rollout=t['rollout'] * 3 // 4)


def sensitivity(row, t, plan):
    variants = {'Slower adoption': slower_rollout(t),
                'Two extra days': dict(activationDays=t['activationDays']+2),
                'More fallbacks': dict(fallbackBps=min(10000, t['fallbackBps']+1000)),
                'Double setup': dict(cleanFee=t['cleanFee']*2, routeFee=t['routeFee']*2)}
    return {name: price(row, dict(t, **delta), plan['action'])['net']
            for name, delta in variants.items()}


def validate(t):
    """Reject unknown inputs, including unexpected content in paired evaluations."""
    import re
    from evidence.ingest import code
    def require(ok):
        if not ok:
            raise ValueError('Check contract, scope or paired evidence fields.')

    def label(value):
        code(value, True)

    counts = {'price','fixed','pool','minimum','tier','tail','baseUnits','candidateUnits',
              'fallbackBps','rollout','activationDays','routeFee','cleanFee','priorCalls',
              'priorBaseUnits','priorPrice'}
    require(isinstance(t,dict) and set(t)==counts|{'region','attested','independent','evaluation'})
    for k in counts:
        require(type(t[k]) is int and 0<=t[k]<=10**12)
    require(t['price'] and t['baseUnits'] and t['candidateUnits'])
    require(t['fallbackBps']<=10000 and t['rollout']<=100 and t['activationDays']<=366)
    require(bool(t['tier']) == bool(t['tail']) and not (t['tier'] and t['pool']))
    require(type(t['attested']) is bool and type(t['independent']) is bool)
    label(t['region'])
    e = t['evaluation']
    if e is None:
        return
    labels = {'baseline','candidate','region','dataset','rubric','workflow'}
    require(isinstance(e,dict) and set(e)==labels|{'tested','pairs'})
    for key in labels:
        label(e[key])
    require(isinstance(e['tested'],str) and re.fullmatch(r'\d{4}-\d\d-\d\d',e['tested']))
    date.fromisoformat(e['tested'])
    require(isinstance(e['pairs'],list) and len(e['pairs'])<=5000)
    seen = set()
    for pair in e['pairs']:
        require(isinstance(pair,dict) and set(pair)=={'id','base','candidate','critical','baseMs','candidateMs','fallbackMs'})
        require(type(pair['fallbackMs']) is int and 0<=pair['fallbackMs']<=3600000)
        label(pair['id'])
        require(pair['id'] not in seen)
        seen.add(pair['id'])
        require(all(type(pair[k]) is bool for k in ('base','candidate','critical')))
        require(all(type(pair[k]) is int and 0<pair[k]<=3600000 for k in ('candidateMs','baseMs')))
