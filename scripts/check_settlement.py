"""Independent per-unit check for all four workflow plan types."""
from pathlib import Path
import random
from fractions import Fraction
from math import ceil
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode=True
from opportunities.fixtures import demo
from opportunities.engine import price

if not __debug__:
    raise SystemExit('Run without -O to enable checks')

r=random.Random(332)
d=demo()
row=d['evidence']['rows'][1]
terms=d['terms'][row['id']]
n=0
for i in range(3000):
    calls=r.randrange(1,1000)
    duplicates=r.randrange(0,calls)
    overlap=r.randrange(duplicates+1)
    eligible=r.randrange(overlap,calls-duplicates+overlap+1)
    row.update(requests=calls,duplicates=duplicates,eligible=eligible,overlap=overlap)
    tier=r.choice([0,r.randrange(1,10000)])
    terms.update(tier=tier,tail=r.randrange(1,999) if tier else 0,pool=0 if tier else r.randrange(10000),
                 price=r.randrange(1,999),fixed=r.randrange(10000),minimum=r.randrange(0,1000000),
                 fallbackBps=r.randrange(10001),rollout=r.randrange(101),activationDays=r.randrange(0,55))
    def settle(units):
        bill=sum(terms['price'] if not tier or k<tier else terms['tail'] for k in range(terms['pool'],units))
        return terms['fixed']+max(bill,terms['minimum'])
    for k in ('hold','route','clean','both'):
        p=price(row,terms,k)
        adoption = Fraction(terms['rollout'],100) * max(0,30-terms['activationDays'])/30
        suppressed = int(adoption*duplicates) if k in ('clean','both') else 0
        available = eligible - (overlap if k=='both' else 0)
        moved = int(adoption*available) if k in ('both','route') else 0
        fallback = ceil(Fraction(moved*terms['fallbackBps'],10000))
        setup = (terms['cleanFee'] if suppressed else 0) + (terms['routeFee'] if moved else 0)
        assert (p['skipped'], p['routed'], p['fallbacks'], p['fee']) == (suppressed, moved, fallback, setup)
        assert 0<=p['skipped']+p['routed']<=calls
        assert p['fallbacks']<=p['routed']
        assert p['before']==settle(calls*12)
        after=settle((calls-p['skipped']-p['routed']+p['fallbacks'])*12+p['routed']*4)
        assert p['after']==after
        assert p['net']==p['before']-after-p['fee']
        n+=1
print('Independent settlement checks passed',n)
