"""Counterfactual replay of an attested independent contract. Money is in micro-USD."""
from datetime import date
from math import expm1, log

from decisions.quality import compare
from lab.contracts import Terms


CONTEXT = ('dataset', 'rubric', 'region', 'workflow', 'baseline', 'candidate')
ATTESTATIONS = {
    'prespecified': 'Lock the candidate, sampling plan and scoring criteria before testing',
    'representative': 'Sample representative eligible work',
    'independent': 'Use distinct, independently sampled business outcomes',
    'fresh': 'Validate once on a new sample unused for candidate selection',
}
# For zero losses, a one-sided 95% upper confidence limit <= 1% first
# occurs at n=299 (20 * 99**n <= 100**n). Never gate on a rounded limit.
MIN_PASSES = 299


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
    return settlement(row, t, action, moved, skipped, fallback)


def settlement(row, t, action, moved, skipped, fallback):
    """Settle a whole contract from already validated original and returned call counts."""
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


def quality(row,t,as_of, *, strict=True):
    e=t['evaluation']
    def run(key,model):
        return dict(dataset=e['dataset'], evaluator=e['rubric'], workload=e['workflow'],model=model,
                    cases={p['id']:dict(passed=p[key],critical=p['critical'],ms=p[key+'Ms'] + (p['fallbackMs'] if key=='candidate' else 0))
                           for p in e['pairs']})
    q=compare(run('base',e['baseline']),run('candidate',e['candidate']))
    # Preserve the original comparison and its reason order for legacy replay.
    reasons=q['reasons']
    cases = q.pop('cases')
    lost = sum(c['before'] and not c['after'] for c in cases)
    gained = sum(c['after'] and not c['before'] for c in cases)
    critical = sum(c['critical'] for c in cases)
    applicability = []
    measured = sum(p['fallbackMs']>0 for p in e['pairs'])
    if measured * 10000 != t['fallbackBps'] * len(e['pairs']):
        # A price mismatch blocks a quote. It does not change which
        # held-out cases were sampled or the measured regression rate.
        reasons.append('Fallback rate differs from paired evidence')
    if e['baseline']!=row['model'] or e['workflow']!=row['workflow'] or e['candidate']==row['model']:
        applicability.append('Model or workflow mismatch')
    if t['region']!=e['region']:
        applicability.append('Residency mismatch')
    if not 0 <= (date.fromisoformat(as_of)-date.fromisoformat(e['tested'])).days <= 30:
        applicability.append('Evaluation outside 30-day window')
    reasons.extend(applicability)
    if (q['base']-q['passed'])*100 > 2*q['count']:
        reasons.append('More than two percentage points lost')
    # Independent sampling is an operator attestation. Unique opaque pair
    # identifiers alone cannot establish independent business outcomes.
    validation = e.get('validation')
    if validation is None:
        applicability.append('Provide a prespecified, independent, representative validation on fresh cases')
    else:
        for field in CONTEXT:
            if validation[field] != e[field]:
                applicability.append(f'Validation {field} mismatch')
        applicability.extend(note for flag, note in ATTESTATIONS.items() if not validation[flag])
    qualified = not applicability and q['count'] >= 40
    n = q['base']
    bound = -expm1(log(.05) / n) if qualified and n and not lost else None
    failures = list(reasons)
    if lost:
        failures.append('Previously passing cases failed')
    if n < MIN_PASSES:
        failures.append(f'Need at least {MIN_PASSES} baseline passes')
    failures.extend(reason for reason in applicability if reason not in failures)
    return dict(q, lost=lost, gained=gained, fallbackCount=measured, criticalCount=critical,
                qualified=qualified, bound=bound, legacyPass=not reasons, strictPass=not failures,
                strictReasons=failures, reasons=failures if strict else reasons)


def evaluate(row,t,as_of, *, strict=True):
    q = quality(row,t,as_of,strict=strict) if t.get('evaluation') and t["evaluation"]["pairs"] else None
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
    # An economics-only estimate never enters the planner or the quote path.
    projection = price(row,t,'route') if strict and row['eligible'] and not route else None
    investigate = bool(projection and q and q['legacyPass'] and not q['lost'] and
                       q['base'] >= MIN_PASSES and 'validation' not in t['evaluation'])
    return dict(pick=best if best['net']>0 else None, plans=plans, quality=q, reasons=reasons,
                projection=projection, investigate=investigate)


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
    fields = set(CONTEXT) | {'tested', 'pairs'}
    require(isinstance(e,dict) and fields <= e.keys() <= fields | {'validation'})
    for key in CONTEXT:
        label(e[key])
    if 'validation' in e:
        proof = e['validation']
        require(isinstance(proof,dict) and proof.keys() == set(CONTEXT) | ATTESTATIONS.keys())
        for key in CONTEXT:
            label(proof[key])
        require(all(type(proof[key]) is bool for key in ATTESTATIONS))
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
