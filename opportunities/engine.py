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
                    cases={p['id']:dict(passed=p[key],critical=p['critical'],ms=p[key+'Ms'])
                           for p in e['pairs']})
    q=compare(run('base',e['baseline']),run('candidate',e['candidate']))
    reasons=q['reasons']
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
    q = quality(row,t,as_of) if t.get('evaluation') else None
    reasons = list(q['reasons']) if q else ['No paired model evaluation']
    clean = row['duplicates'] and t['attested']
    route = row['eligible'] and not reasons
    plans = [price(row,t,'hold')]
    if clean:
        plans.append(price(row,t,'clean'))
    if route:
        plans.append(price(row,t,'route'))
        if clean and row['eligible']>row['overlap']:
            plans.append(price(row,t,'both'))
    best = max(plans,key=lambda p:p['net'])
    if best['net']<=0:
        reasons.append('No positive invoice benefit after fees' if len(plans)>1 else 'No eligible change')
    return dict(pick=best if best['net']>0 else None, plans=plans, quality=q, reasons=reasons)
