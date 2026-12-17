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


@lru_cache(maxsize=1)
def study(file,stamp):
    data=read(file)
    check(data['hash']==digest(protocol()) and data['mode']=='full' and
          len(data['rows'])==72*len(HELD_OUT))
    return dict(summary=data['summary'],paired=data['paired'],hash=data['hash'])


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
