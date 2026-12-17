"""Opaque, write-once decisions. The blind seed is never a public scenario identifier."""
import secrets
from operations import transaction, get, put
from .evidence import snapshot
from .replay import check, prepare, evidence, reveal, number


def begin(path):
    # Use only quarter openings for prepaid businesses so opening balances are known.
    for _ in range(100):
        seed = 10**12+secrets.randbits(96)
        company = secrets.randbelow(6)
        month = 1+(3*secrets.randbelow(4) if company==4 else secrets.randbelow(12))
        cutoff = 8+secrets.randbelow(12)
        w,cfg,_ = prepare(seed,company,month)
        info = evidence(snapshot(w,cutoff,0,cfg))
        if len(info['options'])>1:
            break
    else:
        raise ValueError('No eligible case found. Try another draw.')
    token=secrets.token_hex(16)
    with transaction(path) as db:
        put(db,token,dict(seed=seed,company=company,month=month,cutoff=cutoff,engine=info.pop('pick')))
    return dict(info,token=token,month=month)


def access(path,req):
    token = req['token']
    check(isinstance(token,str) and len(token)==32)
    with transaction(path) as db:
        stored=get(db,token)
        check(stored is not None)
        args=(stored['seed'],stored['company'],stored['month'],stored['cutoff'],0)
        if req['op']=='commit':
            if 'choice' in stored:
                raise ValueError('This decision has already been frozen. Reopen the reveal.')
            r=reveal(*args,choice=req['choice'],delay=req['delay'])
            check(req['choice'] in r['alternatives'] and r['pick']==stored['engine'])
            stored.update(choice=req['choice'],delay=req['delay'])
            put(db,token,stored)
        else:
            check('choice' in stored)
            r=reveal(*args,choice=stored['choice'],delay=req.get('delay',stored['delay']),
                     optimize=req.get('optimize') is True)
            check(r['pick']==stored['engine'])
    return dict(r,token=token,frozen=stored['delay'])
