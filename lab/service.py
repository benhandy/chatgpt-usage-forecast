"""Short, local-only dashboard queries. Full evaluations run in the CLI."""
from functools import lru_cache
import json
from .protocol import DEMO, DEVELOPMENT, HELD_OUT, protocol, digest
from .runner import read, annual
from .contracts import COMPANIES
from .scoring import summary, score
from .world import DEFAULT, EVENTS, BOUNDS, history
from .replay import check, number, reveal
from .blind import begin, access

SEEDS = (DEMO,*DEVELOPMENT,*HELD_OUT)


@lru_cache(maxsize=5)
def sample(folder,seed):
    return annual(seed,folder/'cache')


def diagnostics(rows, policy='Incumbent'):
    """Derive presentation details from locked rows without changing the evaluated policy."""
    def ref(r):
        return [r['seed'], r['company'], r['month']]
    def improvement(r):
        p=r['paths']
        return p[policy]['cost'] - p['Confirmation']['cost']
    monthly=[r for r in rows if r['company'] != 4]
    examples=[]
    for direction in (1,-1):
        r=max(monthly,key=lambda r:direction*improvement(r),default=None)
        if r and direction*improvement(r)>0:
            examples.append(dict(ref=ref(r),difference=improvement(r)))
    totals=[]
    for i in range(len(COMPANIES)):
        cases=[r for r in rows if r['company']==i]
        if not cases:
            continue
        comparable=[r for r in cases if r['covered']]
        low=min(comparable,key=lambda r:r['benefit'],default=None)
        totals.append(dict(company=i, n=len(cases), covered=len(comparable),
            losses=sum(r['benefit']<0 for r in comparable),
            delayHelps=sum(r['delay']['1']<0 for r in comparable),
            wait=ref(min(comparable,key=lambda r:r['delay']['1'])) if any(
                r['delay']['1']<0 for r in comparable) else None,
            affected=sum(r['paths'][policy]['restricted']>0 for r in cases),
            benefit=sum(r['paths']['None']['cost']-r['paths'][policy]['cost'] for r in cases),
            reduced=sum(r['reduced'] for r in cases), lowest=ref(low) if low else None))
    amounts={key:(min if key=='harm' else max)(
        (r['benefit' if key!='regret' else 'regret'] for r in rows if r['covered']),default=None)
        for key in ('win','harm','regret')}
    return dict(companies=totals,examples=examples,amounts=amounts)


@lru_cache(maxsize=1)
def study(file,stamp):
    data=read(file)
    check(data['hash']==digest(protocol()) and data['mode']=='full' and
          len(data['rows'])==72*len(HELD_OUT))
    return dict(summary=data['summary'],paired=data['paired'],hash=data['hash'],
                diagnostics=diagnostics(data['rows']))


def query(folder,req):
    op=req.get('op')
    if op=='begin':
        return begin(folder/'blind.sqlite3')
    if op in ('commit','reopen'):
        return access(folder/'blind.sqlite3',req)
    if op=='study':
        file=folder/'full/report.json'
        if not file.is_file():
            return dict(missing=True)
        return study(file,file.stat().st_mtime_ns)
    seed=req.get('seed',DEMO)
    check(type(seed) is int and seed in SEEDS)
    rows=sample(folder,seed)
    if op=='year':
        return dict(seed=seed, companies=COMPANIES, seeds=SEEDS, events=EVENTS, bounds=BOUNDS,
                    rows=rows, summary=summary(rows), hash=digest(protocol()))
    check(op=='case')
    c=number(req['company'],0,5)
    m=number(req['month'],1,12)
    r=rows[12*c+m-1]
    data=reveal(seed,c,m,req.get('cutoff',r['cutoff']),r['balance'],req.get('controls'),
                req.get('events'),req.get('choice'),req.get('delay',0),req.get('optimize') is True)
    if not req.get('controls') and req.get('events') is None:
        carry=rows[12*c+m-2]['paths']['None']['carry'] if m>1 else 0
        _,_,data['origins']=score(history(seed,c,m),carry,DEFAULT)
        data['annual']=r
    return dict(data,seed=seed)
