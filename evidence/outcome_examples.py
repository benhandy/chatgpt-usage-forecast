"""Generate a new, isolated fictional approval and adjacent invoice cases."""
from argparse import ArgumentParser
from datetime import date, timedelta
import json
from pathlib import Path

from operations import utc
from opportunities import service, recommendation
from opportunities.engine import price
from .follow import pair, synthetic_validation
from .ingest import display, money, check

NAMES = ('match', 'partial', 'critical', 'latency', 'demand', 'unknown', 'unlinked',
         'credit', 'disputed', 'stale', 'mismatch', 'protected', 'ended', 'loss',
         'critical-dispute', 'reused', 'missing-setup', 'adjustment')


def invoice(name, digest, *, percent=68):
    """Invent observations independently of any user's uploaded workspace."""
    check(name in NAMES)
    base, bill = pair(strict=True)
    later = bill['evidence']
    row = next(r for r in later['rows'] if r['id'] == 'triage')
    t = base['terms']['triage']
    level = 51 if name == 'partial' else percent
    costs = price(row, dict(t, rollout=level), 'route')
    post = synthetic_validation(t['evaluation'], 'post')
    post['tested'] = later['start']
    # Distinct example observations. No original selection pairs are reused.
    for i, test in enumerate(post['pairs']):
        test.update(baseMs=280+i%41, candidateMs=201+i%58)
    if name in ('critical','critical-dispute','loss'):
        post['pairs'][1].update(candidate=False, critical=name!='loss')
        post['pairs'][2]['base'] = False
    if name == 'latency':
        for test in post['pairs'][:60]:
            test['candidateMs'] = 520
    if name == 'stale':
        post['tested'] = str(date.fromisoformat(later['start'])-timedelta(days=40))
    if name == 'reused':
        post['pairs'][0]['id'] = t['evaluation']['pairs'][0]['id']
    obs = dict(row='triage', action='route', started=later['start'], active=name!='ended',
               baseline=row['model'], candidate=post['candidate'], percent=level,
               eligible=row['eligible'], switched=costs['routed'], skipped=0, returns=costs['fallbacks'],
               protectedTouched=int(name=='protected'), lostTasks=None, evaluation=post,
               termsConfirmed=True, remainingCovered=True, extraFee=0)
    bill.update(schema='follow-2', observations=[obs], receipt=digest,
                implemented=[dict(row='triage', action='route', reference='sim-event')])
    if name == 'mismatch':
        bill['receipt'] = '0'*64
    if name in ('unknown', 'demand'):
        bill['observations'] = []
    if name in ('unlinked', 'demand'):
        bill['implemented'] = []
    service_cost = costs['after']
    if name == 'demand':
        for k in ('requests','outcomes','units','cached','uncached','duplicates','eligible',
                  'overlap','protected','retries','failures'):
            row[k] //= 2
        service_cost = price(row, t, 'hold')['before']
    row['amount'] = display(service_cost*10**6)
    later['statement'] = display(sum(money(r['amount']) for r in later['rows']))
    for line in bill['lines']:
        if line['row']=='triage':
            line['amount'] = display((service_cost + (10_000_000 if 'disput' in name else 0))*10**6)
    if name != 'missing-setup':
        bill['lines'].append(dict(id='one-time', row='triage', kind='setup', amount='0' if name=='demand' else display(costs['fee']*10**6)))
    if name in ('credit', 'adjustment'):
        bill['lines'].append(dict(id='other', row='triage', kind=name,
                                  amount='-45' if name=='credit' else '0.000001'))
    return bill


def approve(path, base, percent=68):
    """Create a simulation using the normal server-side quote and approval guards."""
    check(base['evidence']['workspace']=='Fictional' and base['evidence']['source']=='synthetic-import')
    v = dict(service.book(base, utc().date().isoformat(), strict=True), simulated=False)
    settings = dict(budget=7_640_000_000, reserve=0, ceiling=None, exclude=[])
    pref = dict(goal='budget', explicit=True, slow=False)
    snapshot = [v['fingerprint'], v['current']]
    answer = recommendation.answers(v, dict(op='advice', snapshot=snapshot, id='triage',
                                              constraints=settings, preference=pref))['decisions'][0]
    selection = dict(id='triage', action='route', percent=percent, base=v['fingerprint'],
                     basis=dict(constraints=settings, preference=pref, proof=answer['proof']))
    scoped = service.dispatch(path, dict(op='list', selection=selection), v)
    request = dict(selection=selection, constraints=settings, strategy='largest',
                   snapshot=[scoped['fingerprint'],scoped['current']])
    preview = service.dispatch(path, dict(request,op='bundle-preview'), v)
    service.dispatch(path, dict(request,op='bundle-approve',token=preview['token']), v)
    saved = service.dispatch(path, dict(op='archive', snapshot=snapshot), v)['saved']
    return v, saved


def generate(directory):
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    files = directory/'cases'
    files.mkdir(mode=0o700)
    base, _ = pair(strict=True)
    _, saved = approve(directory/'private/forecast/imports.sqlite3', base)
    for name in ('initial', *NAMES):
        data = base if name=='initial' else invoice(name, saved['digest'])
        (files/(name+'.json')).write_text(json.dumps(data, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='New disposable directory only')
    generate(parser.parse_args().directory)
