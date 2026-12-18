"""Read-only comparison of a selected plan against the next service window."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import json

from operations import utc
from opportunities.engine import price
from .ingest import check, code, display, loads, money, normalize

KINDS = ('service', 'setup', 'credit', 'adjustment')
SCOPE = ('provider', 'product', 'account', 'project', 'workflow', 'model', 'team', 'owner')
LIMIT = 2**53 - 1
SIMULATIONS = ('matched', 'demand', 'owner', 'disputed', 'stale')


def _bounded(n):
    check(abs(n) <= LIMIT, 'Amount exceeds interactive precision.')
    return n


def _micros(text, signed=False):
    check(isinstance(text, str))
    negative = signed and text.startswith('-')
    n, remainder = divmod(money(text[1:] if negative else text), 10**6)
    check(not remainder, 'Invoice needs more than six decimal places.')
    return _bounded(-n if negative else n)


def _read(data):
    check(isinstance(data, dict) and set(data) ==
          {'schema', 'simulated', 'evidence', 'lines', 'implemented'})
    check(data['schema'] == 'follow-1' and type(data['simulated']) is bool)
    evidence = normalize(data['evidence'])
    ids = {r['id'] for r in evidence['rows']}
    lines = defaultdict(Counter)
    seen = {}
    check(isinstance(data['lines'], list) and len(data['lines']) <= 100000)
    for item in data['lines']:
        check(isinstance(item, dict) and set(item) == {'id', 'row', 'kind', 'amount'})
        identifier, row, kind = code(item['id']), code(item['row']), item['kind']
        check(row in ids and kind in KINDS)
        amount = _micros(item['amount'], kind in ('credit', 'adjustment'))
        check(kind != 'credit' or amount < 0, 'Use a negative credit.')
        if identifier in seen:
            check(seen[identifier] == item, 'Conflicting duplicate invoice line.')
            continue
        seen[identifier] = item
        lines[row][kind] += amount
    documented = {}
    check(isinstance(data['implemented'], list) and len(data['implemented']) <= len(ids))
    for item in data['implemented']:
        check(isinstance(item, dict) and set(item) == {'row', 'action', 'reference'})
        key = code(item['row'])
        check(key in ids and key not in documented)
        check(item['action'] in ('clean', 'route', 'both'))
        code(item['reference'])
        documented[key] = item['action']
    return evidence, lines, documented, len(data['lines']) - len(seen)


def _gates(view, later, now):
    check(later['recorded'] <= now, 'Future invoice evidence.')
    check(all(view[k] == later[k] for k in ('source', 'workspace', 'currency')),
          'Different workspace, source or currency.')
    check(view['end'] == later['start'], 'Service windows are not adjacent.')
    check(view['revision'] < later['revision'] and view['recorded'] <= later['recorded'],
          'Expected a later revision and recording time.')
    blocks = []
    if (date.fromisoformat(now[:10]) - date.fromisoformat(later['end'])).days > 7:
        blocks.append('Stale follow-up evidence')
    if later['totals']['statement_delta'] != '0':
        blocks.append('Later statement is missing or disputed')
    if view['totals']['statement_delta'] != '0':
        blocks.append('Original statement is missing or disputed')
    return blocks


def _measure(old, item, row, lines, implementation, blocked):
    result = dict(id=old['id'], workflow=old['workflow'], owner=old['owner'],
                  action=item['action'], planned=_bounded(item['after'] + item['fee']),
                  plannedFee=item['fee'], implementation='unknown', requests=None,
                  outcomes=None, variance=None, actual=None, volumeAdjusted=None, residual=None,
                  reasons=list(blocked), **dict.fromkeys(KINDS))
    if row is None:
        result['reasons'].append('Workflow missing')
        return result
    if any(old[k] != row[k] for k in SCOPE) or row['attribution'] != old['attribution'] or row['attribution'] not in ('direct', 'mapped'):
        result['reasons'].append('Owner changed' if old['owner'] != row['owner'] else
                                 'Workflow scope or attribution changed')
        return result
    if implementation == item['action']:
        result['implementation'] = 'documented'
    elif implementation:
        result['reasons'].append('Different action documented')
    result.update(requests=row['requests'], outcomes=row['outcomes'])
    if 'service' not in lines:
        result['reasons'].append('Service line missing')
        return result
    result.update({k: _bounded(lines[k]) for k in KINDS})
    result['actual'] = _bounded(sum(lines.values()))
    result['residual'] = _bounded(lines['service'] - _micros(row['amount']))
    if result['residual']:
        result['reasons'].append('Service line differs from recorded charge')
    if not result['reasons'] and row['requests'] is not None and old.get('assumptions'):
        # A volume-only reference holds original nonlinear terms fixed.
        baseline = price(row, old['assumptions'], 'hold')['before']
        if baseline <= LIMIT:
            result['volumeAdjusted'] = baseline
    if row['requests'] != old['requests'] or row['outcomes'] != old['outcomes']:
        result['reasons'].append('Demand or successful outcomes changed or unavailable')
    if not result['reasons']:
        result['variance'] = _bounded(result['actual'] - result['planned'])
    return result


def _account(row):
    return row['provider'], row['product'], row['account']


def compare(view, plan, scenario, raw=None, *, saved=None, original=None, proposed=None):
    """The caller supplies a trusted recomputed plan. Never take browser prices."""
    if scenario == 'upload':
        check(isinstance(raw, str) and len(raw.encode('utf-8')) <= 16_000_000)
        data = loads(raw)
    else:
        check(view['simulated'] and scenario in SIMULATIONS and raw is None,
              'Choose a later file for imported data.')
        data = example(scenario, [p['id'] for p in plan['items']])
    from .observations import separate
    from .outcomes import outcomes
    data, receipt, observations = separate(data)
    later, lines, documented, duplicates = _read(data)
    check(not observations.keys() - {item['id'] for item in plan['items']})
    if view['simulated']:
        check(data['simulated'], 'The demo accepts only a fictional follow-up.')
        now = '2025-08-10T00:00:00Z' if scenario == 'stale' else '2025-08-01T00:00:00Z'
    else:
        check(not data['simulated'] or view['source'] == 'synthetic-import',
              'Use a corresponding synthetic import.')
        now = utc().strftime('%Y-%m-%dT%H:%M:%SZ')
    blocks = _gates(view, later, now)
    if receipt and (not saved or receipt != saved['digest']):
        blocks.append('Different or missing approval receipt')
    # Twelve full billing months do not all have the same number of days.
    def month(source):
        start, end = (date.fromisoformat(source[k]) for k in ('start','end'))
        return start.day == end.day == 1 and (end.year-start.year)*12 + end.month-start.month == 1
    if later['coverage']['days'] != view['coverage']['days'] and not (month(view) and month(later)):
        blocks.append('Different service window lengths')
    before = {r['id']: r for r in view['rows']}
    after = {r['id']: r for r in later['rows']}
    counts = Counter(map(_account, later['rows']))
    rows = []
    selected = set()
    for item in plan['items']:
        key = item['id']
        check(key in before and key not in selected)
        selected.add(key)
        row = after.get(key)
        reasons = list(blocks)
        if row:
            if counts[_account(row)] > 1:
                reasons.append('Shared account in later window')
            if (row['start'], row['end']) != (later['start'], later['end']):
                reasons.append('Partial service window')
        measured = _measure(before[key], item, row, lines[key], documented.get(key), reasons)
        if receipt and key in observations and item['fee'] and 'setup' not in lines[key]:
            measured.update(setup=None, actual=None, variance=None)
            measured['reasons'].append('Setup line missing')
        rows.append(measured)

    def total(field):
        if rows and all(r[field] is not None for r in rows):
            return _bounded(sum(r[field] for r in rows))
        return None

    matched = sum(r['variance'] is not None for r in rows)
    reasons = list(dict.fromkeys(reason for r in rows for reason in r['reasons']))
    if not rows:
        reasons.append('No changed workflows to compare')
    bill = dict(scenario=scenario, simulated=data['simulated'] or view['source']=='synthetic-import', rows=rows, matched=matched,
                total=len(rows), status='unresolved' if not matched else
                'matched' if matched == len(rows) else 'partial',
                reasons=reasons, verifiedSavings=None, duplicates=duplicates,
                excluded=len(set(after) - selected), asOf=now[:10],
                **{k: later[k] for k in ('start', 'end', 'recorded', 'revision', 'currency')},
                **{k: total(k) for k in (*KINDS, 'planned', 'actual', 'variance', 'residual')})


    bill['outcome'] = outcomes(view, plan, bill, later, lines, observations, receipt,
                               saved, original, proposed, now)
    return bill


def example(scenario='matched', ids=('triage',)):
    """Fictional complete service report, priced from the historical Harbor data."""
    from opportunities.fixtures import demo

    check(scenario in SIMULATIONS)
    evidence = demo()['evidence']
    evidence.update(start='2025-07-01', end='2025-08-01', recorded='2025-08-01T00:00:00Z',
                    revision=2)
    lines = []
    target = 'triage' if 'triage' in ids else next(iter(ids), None)
    for row in evidence['rows']:
        row.pop('actor', None)
        row.pop('actor_type', None)
        if row['id'] == target:
            if scenario == 'demand':
                for k in ('requests', 'outcomes', 'units', 'cached', 'uncached', 'duplicates',
                          'overlap', 'eligible', 'protected', 'retries', 'failures'):
                    row[k] //= 2
                row['amount'] = display(money(row['amount']) // 2)
            if scenario == 'owner':
                row['owner'] = 'ops-other'
        amount = row['amount']
        if row['id'] == target and scenario == 'disputed':
            amount = display(money(amount) + money('10'))
        lines.append(dict(id='line-' + row['id'], row=row['id'], kind='service', amount=amount))
    evidence['statement'] = display(sum(money(r['amount']) for r in evidence['rows']))
    return dict(schema='follow-1', simulated=True, evidence=evidence, lines=lines, implemented=[])


def synthetic_validation(evaluation, key):
    """New fictional validation for exercising strict review. Never alter the legacy sample."""
    trial = dict(evaluation, dataset='synthetic-' + key, pairs=[
        dict(id=f'{key}-{i}', base=True, candidate=True, critical=False,
             baseMs=300+i%39, candidateMs=220+i%51, fallbackMs=100 if i%20 == 0 else 0)
        for i in range(600)])
    trial['validation'] = dict(
        prespecified=True, independent=True, representative=True, fresh=True,
        **{name: trial[name] for name in ('workflow','baseline','candidate','region','dataset','rubric')})
    return trial


def pair(*, strict=False):
    """Generate two new three-day fictional input files on the real UTC clock."""
    from opportunities.fixtures import demo

    end = utc().date()
    boundary = end - timedelta(days=3)
    start = boundary - timedelta(days=3)
    base, later = demo(), example()
    for file, left, right in ((base, start, boundary), (later, boundary, end)):
        file['evidence'].update(workspace='Fictional', source='synthetic-import',
                                start=str(left), end=str(right), recorded=f'{right}T00:00:00Z')
    for terms in base['terms'].values():
        terms['evaluation']['tested'] = str(start)
    if strict:
        for key in ('triage', 'extract'):
            terms = base['terms'][key]
            terms['evaluation'] = synthetic_validation(terms['evaluation'], key)
    return base, later


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Print synthetic evidence only.')
    parser.add_argument('sample', choices=('demo', 'baseline', 'later'), default='demo', nargs='?')
    parser.add_argument('--strict', action='store_true', help='Generate new fictional validation for the baseline.')
    args = parser.parse_args()
    output = example() if args.sample == 'demo' else pair(strict=args.strict)[int(args.sample == 'later')]
    print(json.dumps(output, indent=2))
