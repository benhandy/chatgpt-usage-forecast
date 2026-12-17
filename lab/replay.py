"""Expose evidence separately from post-decision outcomes and synthetic experiments."""
from dataclasses import asdict
from calendar import monthrange
from .world import DEFAULT, BOUNDS, EVENTS, history, generate
from .policy import recommend, MENU
from .evidence import snapshot
from .experiment import fork, business
from .forecasting import forecasts
from .contracts import OWNERS


def check(ok):
    if not ok:
        raise ValueError('Check case, timing and scenario ranges.')


def number(x, low, high):
    check(type(x) is int and low<=x<=high)
    return x


def prepare(seed, company, month, controls=None, events=None):
    number(company,0,5)
    number(month,1,12)
    controls = {} if controls is None else controls
    check(type(controls) is dict and controls.keys()<=DEFAULT.keys())
    for k,v in controls.items():
        number(v,*BOUNDS[k])
    cfg = dict(DEFAULT,**controls)
    if events is not None:
        check(type(events) is list and len(events)<=6)
        for e in events:
            check(isinstance(e,dict) and set(e)=={'kind','start','days','strength'} and e['kind'] in EVENTS)
            number(e['start'],1,monthrange(2025,month)[1])
            number(e['days'],1,31)
            number(e['strength'],100,400)
            if e['kind']=='Impossible goal':
                cfg['budget']=20
    world=history(seed,company,month,events)
    tail=[generate(seed,company,m) for m in range(month+1,month+3-(month-1)%3)] if company==4 else []
    return world,cfg,tail


def evidence(view, hide=False):
    advice = recommend(view)
    choices = advice.pop('choices')
    if hide:
        advice.pop('pick')
    return dict(advice, terms=asdict(view['contract']), cutoff=view['cutoff'], length=view['length'],
                rows=view['days'], missing=view['missing'], carry=view['carry'], controls=view['controls'],
                schedule=view['schedule'], options=choices, estimates=forecasts(view))


def sweep(view):
    curves={}
    for field,grid in dict(demand=range(50,161,10), lag=range(5), fee=range(0,401,50),
                           approval=range(8), floor=range(90,101)).items():
        points=[]
        for value in grid:
            # Vary the admissible data latency conservatively. A nonzero extra
            # delay leaves at least the last record missing in a daily feed.
            test=dict(view,controls=dict(view['controls'],**{field:value}))
            if field=='lag' and value:
                test['missing']=[view['cutoff']]
            result=recommend(test)
            points.append([value,result['pick']])
        curves[field]=points
    return curves


def reveal(seed, company, month, cutoff, carry, controls=None, events=None, choice=None,
           delay=0, optimize=False):
    w,cfg,tail=prepare(seed,company,month,controls,events)
    number(cutoff,7,len(w['truth'])-1)
    number(delay,0,7)
    v=snapshot(w,cutoff,carry,cfg)
    info=evidence(v)
    engine=info['pick'] or 'hold'
    choice = engine if choice is None else choice
    check(choice=='hold' or choice in [p['key'] for p in info['options']])
    def run(key, lag=0, detail=False):
        return fork(w,carry,cfg,key,cutoff,tail,lag,detail)
    later = choice
    if optimize:
        later = ((recommend(snapshot(w,cutoff+delay,carry,cfg))['pick'] or 'hold')
                 if cutoff+delay<len(w['truth']) else 'hold')
    paths = dict(none=run('hold',0,True), engine=run(engine,0,True), mine=run(later,delay,True))
    alternatives = {p['key']:run(p['key'])['horizon'] for p in info['options']}
    alternatives['hold']=paths['none']['horizon']
    best=min(alternatives,key=alternatives.get)
    immediate=alternatives[choice]
    return dict(info, company=company, owner=OWNERS[company], month=month, paths=paths,
                choice=choice, executed=later, delay=delay, optimize=optimize, events=w['events'],
                truth=w['truth'], best=best, alternatives=alternatives,
                timing=[run(choice,i)['horizon']-immediate for i in range(8)],
                horizon=month+len(tail), switches=sweep(v),
                divergence=next((i+1 for i,values in enumerate(zip(*(p['path'] for p in paths.values())))
                                 if len(set(values))>1),None))


def reproduce(seed,company,month):
    r=business(seed,company)[month-1]
    return reveal(seed,company,month,r['cutoff'],r['balance'])
