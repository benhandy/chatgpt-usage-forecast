"""Freeze priced assumptions and compare them with subsequently observed cohorts."""
from .analysis import check, integer
from .fixtures import records, COHORTS
from .ownership import PEOPLE

STATES = {'Draft': ['Accepted', 'Dismissed'], 'Accepted': ['In review', 'Dismissed'],
          'In review': ['Closed', 'Dismissed'], 'Closed': [], 'Dismissed': []}
CONTEXT = ('Unknown', 'Expected launch', 'Incident', 'Demand growth')


def freeze(request, model, m, stage):
    owner, context = request['owner'], request['context']
    due, review = request['due'], request['review']
    cfg, pick = model['cfg'], model['current']
    check(not model['changed'] and owner in PEOPLE and context in CONTEXT and
          integer(due, m['through']+1, cfg['start']) and integer(review, cfg['start'], 30),
          'Assign an owner, set the due day by activation and review on or after activation.')
    return dict(cfg=cfg, pick=pick, path=model['path'], base=model['base'], baseline=model['normal'],
                owner=owner, due=due, review=review, context=context, through=m['through'], stage=stage,
                history=[dict(status='Draft', stage=stage, reason='Plan saved', day=m['through'])])


def update(plan, stage, through, status, reason):
    check(stage >= plan['history'][-1]['stage'] and status in STATES[plan['history'][-1]['status']]
          and isinstance(reason, str) and 1 <= len(reason.strip()) <= 180 and reason.isprintable(),
          'Check the transition and add a short reason.')
    plan['history'].append(dict(stage=stage, day=through, status=status, reason=reason.strip()))


def review(plan, source, metrics, stage):
    end, start = metrics['through'], plan['through']
    actual = {g[0]: 0 for g in COHORTS}
    for row in records(source):
        if '-06-' in row['date'] and int(row['date'][-2:]) > start:
            actual[row['id']] += row['amount']
    planned = {k: 0 for k in actual}
    for day in range(start+1, end+1):
        profile = plan['pick'] if day >= plan['cfg']['start'] else plan['base']
        for k, v in profile['byId'].items():
            planned[k] += v
    history = [event for event in plan['history'] if event['stage'] <= stage]
    drift = {k: actual[k]-planned[k] for k in actual}
    largest = max(drift, key=lambda k: abs(drift[k]))
    lead = next(group for group in COHORTS if group[0] == largest)
    safe = max(0, (plan['cfg']['goal']-metrics['spend'])//(30-end)) if end < 30 else None
    return dict(plan, safe=safe, driver=dict(id=largest, workload=lead[-2], amount=drift[largest]),
                history=history, next=STATES[history[-1]['status']],
                planned=plan['path'][end-1], drift=metrics['spend']-plan['path'][end-1],
                observed=actual, expected=planned, toBaseline=plan['baseline']-metrics['spend'])
