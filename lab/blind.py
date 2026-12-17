"""Opaque, write-once decisions. The blind seed is never a public scenario identifier."""
import secrets
from pathlib import Path
from .protocol import digest, protocol


def version():
    return digest([protocol(), Path(__file__).with_name('replay.py').read_text(), 'blind-2'])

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
        put(db,token,dict(version=version(),seed=seed,company=company,month=month,cutoff=cutoff,engine=info.pop('pick')))
    return dict(info,token=token,month=month)


def access(path,req):
    token = req['token']
    check(isinstance(token,str) and len(token)==32)
    with transaction(path) as db:
        stored=get(db,token)
        check(stored is not None)
        if stored.get('version') != version():
            raise ValueError('This decision belongs to a different version. Use the original release.')
        args=(stored['seed'],stored['company'],stored['month'],stored['cutoff'],0)
        if req['op']=='commit':
            if 'choice' in stored:
                raise ValueError('This decision has already been frozen. Reopen the reveal.')
            r=reveal(*args,choice=req['choice'],delay=req['delay'])
            check(req['choice'] in r['alternatives'] and r['pick']==stored['engine'])
            stored.update(receipt=r,choice=req['choice'],delay=req['delay'])
            put(db,token,stored)
        else:
            check('choice' in stored)
            lag = number(req.get('delay', stored['delay']), 0, 7)
            optimize = req.get('optimize') is True
            r = (stored['receipt'] if lag == stored['delay'] and not optimize else
                 reveal(*args, choice=stored['choice'], delay=lag, optimize=optimize))
            check(r['pick']==stored['engine'])
    return dict(r,version=stored["version"],token=token,frozen=stored['delay'])
