"""Validate already pseudonymized evidence without retaining arbitrary source fields."""
from bisect import bisect_left
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import json
import re

HEADER = {'schema', 'workspace', 'source', 'revision', 'recorded', 'start', 'end', 'currency'}
LABELS = {'provider', 'product', 'model', 'unit', 'team', 'workflow'}
CODES = {'id', 'project', 'account', 'actor', 'actor_type', 'owner'}
COUNTS = {'units', 'cached', 'uncached', 'requests', 'outcomes', 'protected', 'eligible',
          'overlap', 'duplicates', 'retries', 'failures', 'latency_ms'}
FIELDS = LABELS | CODES | COUNTS | {'amount', 'start', 'end'}
SCALE = 10**12


def check(condition, message='Invalid metadata fields or values.'):
    if not condition:
        raise ValueError(message)


def loads(text):
    """Load JSON once, before validation. Never echo source text on parse failure."""
    def unique(pairs):
        record = dict(pairs)
        check(len(pairs) == len(record), 'Duplicate JSON key.')
        return record

    try:
        return json.loads(text, object_pairs_hook=unique, parse_float=Decimal,
                          parse_constant=lambda _: check(False))
    except (RecursionError, InvalidOperation, ValueError, TypeError):
        raise ValueError('Malformed JSON or duplicate keys.') from None


def code(value, label=False):
    pattern = r'[A-Za-z0-9][ A-Za-z0-9_.-]{0,63}' if label else r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}'
    check(isinstance(value, str) and re.fullmatch(pattern, value) and value.strip() == value
          and not re.search(r'(^|[ ._-])(sk[-_]|bearer[ ._-]|gh[pousr]_|github_pat_|akia|xox[baprs]-)',
                            value.lower()),
          'Expected a short, non-sensitive identifier.')
    return value


def count(value):
    check(type(value) is int and 0 <= value <= 10**15, 'Expected a bounded whole count.')
    return value


def outcomes(attempts):
    """Count each successful business unit once across the entire workflow window."""
    successful = set()
    for job, ok in attempts:
        code(job)
        check(type(ok) is bool)
        if ok:
            successful.add(job)
    return len(successful)


def day(value):
    check(isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value))
    try:
        check(date.fromisoformat(value).isoformat() == value)
    except ValueError:
        raise ValueError('Invalid service date.') from None
    return value


def money(text, *, aggregate=False):
    """Integer trillionths of the currency unit throughout summation and allocation."""
    # A sum of up to 100,000 charges can have five more digits than a row.
    digits = 19 if aggregate else 14
    check(isinstance(text, str) and re.fullmatch(r'(0|[1-9][0-9]{0,%d})(\.[0-9]{1,12})?' % digits, text),
          'Use a nonnegative decimal string with at most 12 places.')
    whole, _, fraction = text.partition('.')
    return int(whole)*SCALE + int(fraction.ljust(12, '0'))


def display(value):
    whole, fraction = divmod(abs(value), SCALE)
    return ('-' if value < 0 else '') + f'{whole}.{fraction:012}'.rstrip('0').rstrip('.')


def header(data):
    check(isinstance(data, dict) and HEADER <= data.keys() and data['schema'] == 'spend-1')
    check(count(data['revision']) >= 1)
    check(isinstance(data['currency'], str) and re.fullmatch('[A-Z]{3}', data['currency']))
    code(data['workspace'])
    code(data['source'])
    stamp = data['recorded']
    check(isinstance(stamp, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', stamp))
    try:
        datetime.fromisoformat(stamp[:-1])
    except ValueError:
        raise ValueError('Invalid UTC record timestamp.') from None
    check(day(data['start']) < day(data['end']) <= day(stamp[:10]), 'Incomplete service window.')
    return {k: data[k] for k in sorted(HEADER)}


def validate_row(raw, meta):
    required = {'id', 'provider', 'product', 'account', 'amount'}
    check(isinstance(raw, dict) and required <= raw.keys() <= FIELDS,
          'Check required fields and remove unsupported columns.')
    r = {k: raw.get(k) for k in sorted(FIELDS)}
    for k in LABELS | CODES:
        if k in required or r[k] is not None:
            code(r[k], k in LABELS)
    r['actor_type'] = raw.get('actor_type', 'unknown')
    prefix = {'person': 'p-', 'service': 'svc-'}.get(r['actor_type'])
    if prefix:
        check(r['actor'] and r['actor'].startswith(prefix) and len(r['actor']) > len(prefix))
    else:
        check(r['actor_type'] == 'unknown' and r['actor'] is None, 'Actor must be pseudonymous.')
    r['amount'] = display(money(r['amount']))
    for k in ('start', 'end'):
        r[k] = day(raw.get(k, meta[k]))
    check(meta['start'] <= r['start'] < r['end'] <= meta['end'], 'Row outside service period.')
    for k in COUNTS:
        if r[k] is not None:
            count(r[k])
    check((r['unit'] is None) == (r['units'] is None))
    if r['units'] is None:
        check(r['cached'] is None and r['uncached'] is None)
    else:
        check(sum(r[k] or 0 for k in ('cached', 'uncached')) <= r['units'])
    if r['requests'] is not None:
        for k in ('outcomes', 'retries', 'failures'):
            check((r[k] or 0) <= r['requests'])
        check((r['outcomes'] or 0) + max(r['failures'] or 0, r['retries'] or 0) <= r['requests'],
              'Distinct successes exceed available attempts.')
        movable = (r['eligible'] or 0) + (r['duplicates'] or 0) - (r['overlap'] or 0)
        check(movable + (r['protected'] or 0) <= r['requests'], 'Inconsistent traffic counts.')
    if r['overlap'] is not None:
        check(r['overlap'] <= min(r['eligible'] or 0, r['duplicates'] or 0))
    r['attribution'] = 'direct' if r['workflow'] or r['team'] else 'unassigned'
    return r


SCOPE = ('provider', 'product', 'account', 'project')


def rules(mappings):
    check(isinstance(mappings, list) and len(mappings) <= 10000)
    groups = {}
    base = set(SCOPE) | {'start', 'end'}
    for rule in mappings:
        check(isinstance(rule, dict) and base <= rule.keys())
        scope = tuple(code(rule[k], k in LABELS) for k in SCOPE)
        check(day(rule['start']) < day(rule['end']))
        if 'basis_points' in rule:
            weights = rule['basis_points']
            check(rule.keys() == base | {'basis_points'} and isinstance(weights, dict)
                  and 0 < len(weights) <= 100)
            check(sum(count(v) for v in weights.values()) <= 10000)
            for team in weights:
                code(team, True)
        else:
            check(base | {'team'} <= rule.keys() <= base | {'team', 'owner', 'workflow'})
            for field in rule.keys()-base:
                code(rule[field], field in LABELS)
        groups.setdefault(scope, []).append(rule)
    for group in groups.values():
        group.sort(key=lambda r: r['start'])
        check(all(a['end'] <= b['start'] for a, b in zip(group, group[1:])),
              'Overlapping rules for one project.')
    return groups


def allocate(r, groups):
    group = groups.get(tuple(r[k] for k in SCOPE), [])
    index = bisect_left(group, r['end'], key=lambda item: item['start'])
    cost = money(r['amount'])
    if not index or group[index-1]['end'] <= r['start']:
        return 0 if r['team'] else cost
    rule = group[index-1]
    check(rule['start'] <= r['start'] and rule['end'] >= r['end'],
          'Split this row at the mapping boundary.')
    if 'basis_points' not in rule:
        for k in ('team', 'owner', 'workflow'):
            if k in rule:
                check(not r[k] or r[k] == rule[k], 'Conflicting direct and mapped evidence.')
                r[k] = rule[k]
        r['attribution'] = 'mapped'
        return 0
    check(not r['team'], 'Cannot allocate a charge that already has a team.')
    r['attribution'] = 'allocated'
    weights = rule['basis_points']
    target = cost * sum(weights.values()) // 10000
    parts = {team: cost*w//10000 for team, w in weights.items()}
    order = sorted(weights, key=lambda t: (-(cost*weights[t] % 10000), t))
    for team in order[:target - sum(parts.values())]:
        parts[team] += 1
    r['allocation'] = {team: display(parts[team]) for team in sorted(parts)}
    return cost - target


def coverage(meta, rows):
    first, through = date.fromisoformat(meta['start']), date.fromisoformat(meta['end'])
    next_day, represented = first, 0
    for r in sorted(rows, key=lambda x: x['start']):
        start, end = date.fromisoformat(r['start']), date.fromisoformat(r['end'])
        represented += max(0, (end-max(next_day, start)).days)
        next_day = max(end, next_day)
    return dict(days=(through-first).days, represented=represented)


def normalize(data):
    meta = header(data)
    check({'rows'} <= data.keys() <= HEADER | {'rows', 'statement', 'mappings'})
    check(isinstance(data['rows'], list) and 0 < len(data['rows']) <= 100000,
          'Expected one to 100,000 rows.')
    groups = rules(data.get('mappings', []))
    rows, seen = [], set()
    total = unallocated = 0
    for index, raw in enumerate(data['rows'], 1):
        try:
            row = validate_row(raw, meta)
            check(row['id'] not in seen, 'Duplicate source row identifier.')
            seen.add(row['id'])
            unallocated += allocate(row, groups)
        except ValueError as exc:
            raise ValueError(f'Row {index}: {exc}') from None
        cost = money(row['amount'])
        total += cost
        rows.append(row)
    statement = money(data['statement']) if data.get('statement') is not None else None
    totals = dict(amount=display(total), unallocated=display(unallocated),
                  assigned=display(total-unallocated),
                  statement_delta=display(statement-total) if statement is not None else None)
    return dict(meta, rows=rows, totals=totals, coverage=coverage(meta, rows))
