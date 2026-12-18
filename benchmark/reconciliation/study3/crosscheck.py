"""Overlap checks restricted to inventory metadata and upstream financial ledgers."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import ledger
from leakage import digest, vector

PRIOR = ('1ae776df6b093175d6feb35abe0c7052e7927f041a5d1e8308e3c6012ce677b9',
         'a1fefadb59f36f9427862cbd0974ab2aff977251c0a04d091a781e092ed941de')


def demand(value, message):
    if not value:
        raise ValueError(message)


def contrast(fresh, old):
    a, b = set(fresh), set(old)
    return dict(fresh=len(a), previous=len(b), unique_overlap=len(a & b),
                matching_cases=sum(item in b for item in fresh))


def flatten(items):
    return [j for i in items for j in (i, i['repeat']) if j]


def compare(index, profiles, old):
    results = {}
    for key in ('id', 'sha256', 'ledger', 'trace', 'fingerprint', 'exact', 'shape'):
        def values(items):
            return [x[key] for x in items if x[key] is not None]
        results[key] = contrast(values(index), values(old['inputs']))
    for key in ('sha256', 'ledger'):
        results['including_repeats_'+key] = contrast([i[key] for i in flatten(index)],
                                                      [i[key] for i in flatten(old['inputs'])])
    results['profiles'] = contrast(list(profiles.values()), list(old['grammar_profiles'].values()))
    for k, n in (('profiles', 24), ('id', 600), ('sha256', 600), ('ledger', 600),
                 ('including_repeats_sha256', 744), ('including_repeats_ledger', 744)):
        demand(results[k]['fresh'] == n and not results[k]['unique_overlap'], k+' collision')
    return results


def repeated(index):
    rows = []
    for d in range(24):
        block = [r for r in index if r['layout'] == d]
        row = dict(design=d, primary=len(block), related=sum(bool(i['repeat']) for i in block))
        for key in ('shape', 'fingerprint', 'exact'):
            row[key] = sorted(Counter(i[key] for i in block if i[key]).values(), reverse=True)
        rows.append(row)
    return rows


def financial(cases):
    results = dict(account=[], invoice=[], financial_vector=[], family=[], roles=[])
    for case in cases:
        rows = [r for t in case['data']['tables'] for r in t['rows']
                if r['kind'] in ('subscription', 'service', 'credit', 'tax', 'adjustment')]
        results['account'].append(digest(rows[0]['account']))
        results['invoice'].append(digest(rows[0]['invoice']))
        results['financial_vector'].append(vector(rows))
        results['family'].append(digest(case['truth']['family']))
        results['roles'].append(digest(sorted(rows[0].keys())))
    return results


def audit(cases, inventory, paths):
    report = dict(repeats_by_design=repeated(inventory['inputs']))
    prior, money = [], []
    seeds = ('aa0f65da9b35612cff5c99ee7b992a02','7e10ee930c3d814d853f29c5016e7ab2')
    current = financial(cases)
    for n, p in enumerate(paths):
        raw = Path(p).read_bytes()
        demand(sha256(raw).hexdigest() == PRIOR[n], 'prior inventory changed')
        old = json.loads(raw)
        demand(old['seed_sha256'] != inventory['seed_sha256'], 'seed repeated')
        demand(all(old['files'][f] == inventory['files'][f]
                   for f in ('ledger.py', 'score.py')), 'measurement drift')
        demand(len(old['inputs']) == 600 and digest(old['inputs']) == old['ordered_sha256'],
               'incorrect prior inventory')
        demand(sha256(seeds[n].encode()).hexdigest() == old['seed_sha256'], 'seed mismatch')
        originals = list(ledger.cases(seeds[n]))
        demand([digest(r) for r in originals] == [i['ledger'] for i in old['inputs']],
               'prior ledger mismatch')
        money.append(financial(originals))
        prior.append(old)
    combined = dict(inputs=[i for d in prior for i in d['inputs']],
                    grammar_profiles={str((n,k)): v for n,d in enumerate(prior)
                                      for k,v in d['grammar_profiles'].items()})
    for name, old in zip(('first', 'second', 'union'), (*prior, combined), strict=True):
        report[name] = compare(inventory['inputs'], inventory['grammar_profiles'], old)
    joined = {k:money[0][k] + money[1][k] for k in current}
    for name, previous in zip(('first', 'second', 'union'), (*money, joined), strict=True):
        report[name].update({k:contrast(current[k], previous[k]) for k in current})
    # Retain even ordinary single-table grammars also seen in older designs.
    prior_items = combined['inputs']
    for row in report['repeats_by_design']:
        items = [i for i in inventory['inputs'] if i['layout'] == row['design']]
        for key in ('shape', 'fingerprint', 'exact'):
            def tokens(block):
                return [i[key] for i in block if i[key]]
            row[key+'_seen_previously'] = contrast(tokens(items), tokens(prior_items))['matching_cases']
        now = {i['fingerprint'] for i in items}
        ratios = []
        for challenge, earlier in enumerate(prior, 1):
            for d in range(24):
                then = {i['fingerprint'] for i in earlier['inputs'] if i['layout'] == d}
                overlap, union = len(now & then), len(now | then)
                ratios.append((overlap / union, overlap, union, challenge, d))
        _, n, total, challenge, d = max(ratios)
        row['nearest_jaccard'] = dict(challenge=challenge, layout=d, intersection=n, union=total)
    return report
