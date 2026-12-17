"""Seeded, exogenous daily demand. Scenario tags stay in the evaluator."""
import hashlib
from datetime import date, timedelta
from calendar import monthrange
from .contracts import terms

EVENTS = ('Growth', 'Flash spike', 'Retries', 'Duplicates', 'Rate hike', 'Discount ends',
          'Quality drop', 'Failed rollout', 'Protected surge', 'Reporting lag', 'Correction',
          'Missing feed', 'Quiet', 'Impossible goal')
DEFAULT = dict(approval=1, rollout=85, floor=95, budget=100, fee=100, demand=100, lag=0)
BOUNDS = dict(approval=(0,7), rollout=(0,100), floor=(90,100), budget=(20,200),
              fee=(0,400), demand=(25,250), lag=(0,4))


def draw(seed, company, stamp, key, n):
    token = f'{seed}/{company}/{stamp}/{key}'.encode()
    return int.from_bytes(hashlib.blake2s(token, digest_size=8).digest(), 'big') % n


def shocks(seed, company, month):
    def roll(k, n):
        return draw(seed, company, month, k, n)
    rows = []
    for i in range(1 + (roll('extra', 4) == 0)):
        event = EVENTS[roll(f'event{i}', 13)]
        start = 3 + roll('start'+str(i), 22)
        length = 1 + roll('length'+str(i), 7)
        if event == 'Quiet':
            continue
        if event in ('Rate hike', 'Discount ends'):
            length = 32-start
        if event == 'Flash spike':
            length = 2
        rows.append(dict(kind=event, start=start, days=length, strength=150+roll('size'+str(i), 130)))
    return rows


def generate(seed, company, month, custom=None, year=2025):
    events = shocks(seed, company, month) if custom is None else custom
    first = date(year, month, 1)
    truth, stream, schedule = [], [], []
    for e in events:
        if e['kind'] in ('Rate hike','Discount ends'):
            schedule.append(dict(effective=e['start'], end=e['start']+e['days']-1,
                                 known=e['start']-(6 if e['kind']=='Discount ends' else 0),
                                 rate=100+(e['strength']-100)//4))
    for i in range(-55, monthrange(year, month)[1]+1):
        day = first+timedelta(days=i-1)
        def rand(key, size):
            return draw(seed, company, day, key, size)
        active = {e['kind']: e['strength'] for e in events if e['start'] <= i < e['start']+e['days']}
        weekday = day.weekday() < 5
        n = [2100,1930,1320,2020,1700,1860][company]
        n = n * (90+day.month*2+rand('noise',25)-12)//100
        if not weekday:
            n = n * [50,12,135,98,70,46][company]//100
        if company == 2 and day.month in (11,12):
            n = n * 17//10
        if company == 4:
            n = 0 if rand('idle',5)==0 else n * (50+rand('research',135))//100
        if company == 1 and day.day in (11,12,13):
            n *= 2
        for k in ('Growth','Flash spike'):
            n = n*active.get(k,100)//100
        protected = n*active.get('Protected surge',100)//300
        batch = n - n//3
        dup = n*(3+rand('dup',12))*active.get('Duplicates',100)//10000
        retry = n*(2+rand('retry',4))*active.get('Retries',100)**2//1000000
        rate = max((e['rate'] for e in schedule if e['effective']<=i<=e['end']),default=100)
        row = dict(day=i, date=str(day), batch=batch, overlap=dup//2, duplicate=dup-dup//2,
                   protected=protected, retries=retry, outcomes=protected+batch,
                   batchRate=6 if 'Growth' in active else 8, rate=rate,
                   quality=87 if 'Quality drop' in active else 96+rand('quality',4),
                   latency=270+rand('latency',155))
        truth.append(dict(row, adoption=0 if 'Failed rollout' in active else 60+rand('adopt',41),
                          slip=rand('slip',3)))
        lag = 2 if 'Reporting lag' in active else 0
        if 'Missing feed' not in active:
            if 'Correction' in active:
                stream.append(dict(row, batch=batch//2, recorded=i+lag, revision=1))
                stream.append(dict(row, recorded=i+lag+3, revision=2))
            else:
                stream.append(dict(row, recorded=i+lag, revision=1))
    return dict(terms=terms(company,month,year), month=month, truth=truth[56:],
                stream=stream, events=events, schedule=schedule)


def history(seed, company, month, custom=None, year=2025):
    """Use actual preceding source versions as warm-up, including publication offsets."""
    world = generate(seed, company, month, custom, year)
    if month == 1:
        return world
    prior = []
    offset = 0
    for m in range(month-1, max(0,month-4), -1):
        earlier = generate(seed,company,m,None,year)
        offset += len(earlier['truth'])
        prior.extend(dict(r,day=r['day']-offset,recorded=r['recorded']-offset)
                     for r in earlier['stream'] if r['day']-offset>=-55)
        if offset>=56:
            break
    world['stream'] = prior+[r for r in world['stream'] if r['day']>0]
    return world
