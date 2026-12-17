"""Matched longitudinal paths. Settlement is strictly downstream of choice."""
from functools import lru_cache

from lab.evidence import snapshot
from lab.experiment import fork
from lab.policy import POLICIES, decide, recommend
from lab.world import DEFAULT, history

from .policy import assess, buffer

STRATEGIES = ('None', *POLICIES, 'Buffer', 'Challenger')


def choose(strategy, quote, target, length, balance):
    previous = False
    first = None
    abstentions = 0
    for day in range(7, length):
        view, menu = quote(day, balance)
        if menu['pick'] is None:
            previous = False
            abstentions += 1
            continue
        first = first or day
        if strategy == 'None':
            return 'hold', None, first, abstentions, None
        if strategy == 'Buffer':
            key = buffer(menu, target)
        elif strategy == 'Challenger':
            key = assess(view, menu)['pick']
        else:
            key = decide(strategy, menu, target, previous)
        if key != 'hold':
            cost = next(p['cost'] for p in menu['choices'] if p['key'] == key)
            return key, day, day, abstentions, cost
        previous = menu['pick'] != 'hold'
    return 'hold', None, first, abstentions, None


def evaluate(world, tail, strategy, balance, quote):
    target = world['terms'].budget
    key, day, cutoff, skipped, projection = choose(strategy, quote, target, len(world['truth']), balance)

    def price(action, delay=0):
        return fork(world, balance, DEFAULT, action, cutoff or 0, tail, delay)

    settled = price(key)
    untouched = price('hold')
    regret = harm = delay = None
    if cutoff:
        _, menu = quote(cutoff, balance)
        best = min(price(p['key'])['horizon'] for p in menu['choices'])
        regret = settled['horizon'] - best
        harm = max(0, settled['horizon'] - untouched['horizon'])
        delay = price(key, 3)['horizon'] - settled['horizon']
    early = bool(day and (not untouched['crossing'] or day < untouched['crossing']))
    return dict(key=key, day=day, cutoff=cutoff, projected=projection, balance=balance,
                abstentions=skipped, regret=regret, harm=harm, delay3=delay,
                early=early, falseWarning=early and untouched['cost'] <= target,
                **{k: settled[k] for k in ('cost', 'exposure', 'outcomes', 'blockedDays',
                                           'quality', 'fee', 'carry', 'start', 'lost')})


def company_year(seed, company):
    worlds = [history(seed, company, m) for m in range(1, 13)]
    balances = dict.fromkeys(STRATEGIES, 0)
    result = []
    for i, world in enumerate(worlds):
        @lru_cache(maxsize=None)
        def quote(day, balance, book=world):
            view = snapshot(book, day, balance)
            return view, recommend(view)

        later = worlds[i+1:i+3-i%3] if world['terms'].quarterly else []
        policies = {k: evaluate(world, later, k, balances[k], quote) for k in STRATEGIES}
        balances = {k: v['carry'] for k,v in policies.items()}
        result.append(dict(seed=seed, company=company, month=i+1,
                           target=world['terms'].budget, policies=policies))
    return result


def fits(row, strategy):
    p = row['policies'][strategy]
    return p['day'] is not None and p['projected'] <= row['target']


def summarize(rows, strategy):
    paths = [r['policies'][strategy] for r in rows]
    predicted = [p for r,p in zip(rows, paths) if fits(r, strategy)]
    fixed = [p for r,p in zip(rows, paths) if fits(r, 'Incumbent')]
    quality = [p['quality'] for p in paths if p['quality'] is not None]
    exposure = sorted(p['exposure'] for p in paths)
    result = {k: sum(p[k] or 0 for p in paths) for k in (
        'exposure', 'cost', 'fee', 'outcomes', 'lost', 'blockedDays', 'abstentions')}
    base = sum(r['policies']['None']['cost'] for r in rows)
    covered = [p for p in paths if p['cutoff'] is not None]
    count = len(covered)
    # Isolated quarterly forks overlap, so report means rather than a dollar total.
    def average(field):
        return sum(p[field] for p in covered) / count if count else None

    return dict(result, n=len(paths), requests=sum(p['day'] is not None for p in paths),
                expired=sum(bool(p['day'] and not p['start']) for p in paths),
                fits=len(predicted), misses=sum(p['exposure'] > 0 for p in predicted),
                missExposure=sum(p['exposure'] for p in predicted),
                fixedN=len(fixed), fixedMisses=sum(p['exposure'] > 0 for p in fixed),
                fixedExposure=sum(p['exposure'] for p in fixed),
                earlyWarnings=sum(p['early'] for p in paths),
                falseWarnings=sum(p['falseWarning'] for p in paths),
                uncovered=len(paths) - count, harmful=sum(p['harm'] > 0 for p in covered),
                benefit=base-result['cost'], regret=average('regret'), delay3=average('delay3'),
                quality=min(quality, default=None),
                p95Exposure=exposure[(95 * len(exposure) - 1)//100],
                worstExposure=exposure[-1])
