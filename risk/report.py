"""Preregistered cohorts, gate, diagnostics and paired summaries."""
from hashlib import sha256
from pathlib import Path

from lab.contracts import COMPANIES
from lab.evidence import snapshot
from lab.experiment import year
from lab.policy import recommend
from lab.protocol import HELD_OUT, digest, protocol
from lab.world import history

from .policy import assess
from .study import STRATEGIES, company_year, summarize

SEEDS = tuple(range(814501, 814521))
EXPECTED = dict(requests=973, fits=847, misses=279, missExposure=32941049)


def registration():
    local = Path(__file__).parent
    inputs = {name: sha256((local/name).read_bytes()).hexdigest()
              for name in ('policy.py', 'study.py', 'report.py')}
    return dict(schema='downside-1', lab=protocol(), sources=inputs, seeds=list(SEEDS))


def original(seeds=HELD_OUT):
    """Rebuild the historical diagnostic using the unmodified first study."""
    results = dict.fromkeys(EXPECTED, 0)
    for seed in seeds:
        for row in year(seed):
            path = row['paths']['Incumbent']
            if not path['day']:
                continue
            results['requests'] += 1
            world = history(seed, row['company'], row['month'])
            menu = recommend(snapshot(world, path['day'], row['balance']))
            if menu['pick'] != path['key']:
                raise ValueError('Historical decision mismatch')
            quoted = next(p for p in menu['choices'] if p['key'] == path['key'])
            if quoted['cost'] <= row['goal']:
                results['fits'] += 1
                results['misses'] += path['exposure'] > 0
                results['missExposure'] += path['exposure']
    return results


def gates(old, new):
    return {
        'Fixed cohort exposure decreased': new['fixedExposure'] < old['fixedExposure'],
        'Total exposure decreased': new['exposure'] < old['exposure'],
        'P95 exposure did not increase': new['p95Exposure'] <= old['p95Exposure'],
        'Exposure per projected fit did not increase':
            new['missExposure'] * old['fits'] <= old['missExposure'] * new['fits'],
        'Retained at least 90% of projected fit count':
            new['fits'] > 0 and new['fits'] * 10 >= old['fits'] * 9,
        'No additional uncovered cycles': new['uncovered'] <= old['uncovered'],
        'No additional harmful cases': new['harmful'] <= old['harmful'],
        'All-in cost did not increase': new['cost'] <= old['cost'],
        'Protected outcomes preserved':
            new['lost'] == 0 and old['outcomes'] == new['outcomes'],
        'Routed quality stayed within guard':
            new['quality'] is None or new['quality'] >= 95,
    }


def case(seed, company, month):
    row = company_year(seed, company)[month - 1]
    world = history(seed, company, month)
    for p in row['policies'].values():
        p['diagnostic'] = assess(snapshot(world, p['cutoff'] or 7, p['balance']))
    return row


def summary(rows, previous):
    def subset(batch, keys):
        result = {}
        for strategy in STRATEGIES:
            stats = summarize(batch, strategy)
            result[strategy] = {field: stats[field] for field in keys}
        return result

    policies = {k: summarize(rows,k) for k in STRATEGIES}
    checks = gates(policies['Incumbent'], policies['Challenger'])
    companies = {name: subset([r for r in rows if r['company'] == i],
                              ('cost','exposure','benefit','misses','fits','harmful'))
                 for i,name in enumerate(COMPANIES)}
    paired = {}
    for seed in SEEDS:
        stats = subset([r for r in rows if r['seed'] == seed],
                       ('exposure','fixedExposure','cost','harmful'))
        paired[str(seed)] = {k: stats['Challenger'][k] - v for k,v in stats['Incumbent'].items()}
    return dict(n=len(rows), protocol=digest(registration()), original=previous,
                seeds=list(SEEDS), policies=policies, companies=companies,
                passed=all(checks.values()), gates=checks, pairedDeltas=paired, rowsHash=digest(rows))
