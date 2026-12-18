"""Raw denominators, paired transitions, financial exposure and machine-only timings."""
import csv
from collections import Counter
from decimal import Decimal
from statistics import median

ENGINES = ('baseline', 'candidate')
DIMS = ('layout', 'family', 'currency', 'format', 'difficulty', 'evidence')
CLASSES = ('auto', 'one', 'two')


def ratio(values):
    values = list(values)
    return [sum(map(bool, values)), len(values)]


def metrics(rows, key):
    cases = [r[key] for r in rows]
    eligible = [r[key] for r in rows if r['case']['evidence'] in CLASSES]
    caution = [r[key] for r in rows if r['case']['evidence'] not in CLASSES]
    by_class = {e: ratio(r[key]['correct'] for r in rows if r['case']['evidence'] == e)
                for e in CLASSES}
    repeats = [c['repeat'] for c in cases if 'repeat' in c]
    return dict(by_class, answerable=ratio(c['correct'] for c in eligible),
                precision=ratio(c['correct'] for c in cases if c['settled']),
                cold_precision=ratio(c['cold']['correct'] for c in cases if c['cold']['settled']),
                safe_caution=ratio(not c['unsafe'] for c in caution),
                gap=ratio(r[key]['gap_correct'] and not r[key]['unsafe'] for r in rows
                          if r['case']['evidence'] == 'dispute'),
                unsafe=sum(c['unsafe'] for c in cases), exceptions=sum(bool(c['exceptions']) for c in cases),
                scales=sum(c['scale_error'] for c in cases), false_merge=sum(c['false_merge'] for c in cases),
                missed_match=ratio(c['missed_match'] for c in eligible if c['multi']),
                full_trail=ratio(c['trace_correct'] for c in eligible if c['correct']),
                complete_rows=[sum(c[k] for c in eligible if c['correct'])
                               for k in ('rows_checked', 'rows_required')],
                privacy=sum(c['privacy'] for c in cases),
                external_proxy=sum(c['external_proxy'] for c in cases),
                questions=sum(c['questions'] for c in eligible),
                extra_questions=sum(c['avoidable'] for c in eligible),
                undo=ratio(c['undo'] for c in cases if c['undo'] is not None),
                repeat_correct=ratio(c['correct'] for c in repeats),
                repeat_unsafe=sum(c['unsafe'] for c in repeats),
                opt_in=sum(c['opt_in'] for c in repeats),
                reused=sum(c['calls'][0]['reused'] for c in repeats),
                effort_first=sum(c['steps'] for c in cases if 'repeat' in c),
                effort_repeat=sum(c['steps'] for c in repeats),
                first_fact_ns=times(c.get('first_fact_ns') for c in cases),
                decision_ns=times(c.get('decision_ns') for c in cases))


def times(values):
    known = sorted(v for v in values if v is not None)
    return dict(n=len(known), median=median(known) if known else None)


def comparison(rows):
    return dict(n=len(rows), gains=sum(r['candidate']['correct'] and not r['baseline']['correct'] for r in rows),
                losses=sum(r['baseline']['correct'] and not r['candidate']['correct'] for r in rows),
                **{k:metrics(rows, k) for k in ENGINES})


def exposure(rows, key, field):
    amounts = {}
    for r in rows:
        values = [Decimal(c['score'][field]) for c in r[key]['calls'] if c['score'].get(field) is not None]
        if values:
            amounts[r['case']['id']] = max(values)
    return dict(comparable=len(amounts), sum_abs=str(sum(amounts.values())),
                max_abs=str(max(amounts.values())) if amounts else None,
                worst=max(amounts, key=amounts.get) if any(amounts.values()) else None)


def money(rows):
    return {k:{currency:{f:exposure([r for r in rows if r['case']['currency'] == currency], k, f)
                         for f in ('error', 'due_error')} for currency in sorted({r['case']['currency'] for r in rows})}
            for k in ENGINES}


def flattened(row):
    c = row['case']
    src = {k:c[k] for k in ('id', *DIMS, 'period', 'amount', 'due', 'gap', 'authority')}
    src['sha256'] = next(iter(c['documents'].values()))
    src['change'] = int(row['candidate']['correct']) - int(row['baseline']['correct'])
    fields = ('correct', 'unsafe', 'reason', 'settled', 'fact', 'amount', 'currency', 'authority',
              'due', 'gap', 'gap_correct', 'error', 'due_error', 'scale_error', 'false_merge',
              'missed_match', 'trace_correct', 'rows_checked', 'rows_required', 'questions', 'avoidable',
              'steps', 'undo', 'privacy', 'external_proxy', 'first_fact_ns', 'decision_ns', 'path_ns')
    for key in ENGINES:
        src.update({key+'_'+field: row[key][field] for field in fields})
        src.update({key+'_repeat_'+field: row[key].get('repeat', {}).get(field)
                    for field in ('steps', 'opt_in', 'unsafe', 'correct')})
        for field in ('title', 'caption', 'detail'):
            src[key+'_'+field] = row[key]['calls'][row[key]['steps']]['preview'].get(field)
    return src


def csvfile(path, items):
    with path.open('x', newline='', encoding='utf-8') as f:
        table = csv.DictWriter(f, fieldnames=list(items[0]))
        table.writeheader()
        table.writerows(items)


def fraction(values):
    return f'{values[0]}/{values[1]}' if values[1] else '—'


def write(rows, out):
    card = dict(overall=comparison(rows), exposure=money(rows), groups={}, worst={})
    grouped = []
    for dim in DIMS:
        groups = card['groups'][dim] = {}
        for v in sorted({r['case'][dim] for r in rows}):
            group = groups[str(v)] = comparison([r for r in rows if r['case'][dim] == v])
            for engine in ENGINES:
                record = dict(dimension=dim, group=v, version=engine, n=group['n'],
                              gains=group['gains'], losses=group['losses'])
                for m, value in group[engine].items():
                    if isinstance(value, list):
                        record[m], record[m+'_n'] = value
                    elif not isinstance(value, dict):
                        record[m] = value
                grouped.append(record)
        coverage = {k:pair[0]/pair[1] for k, g in groups.items() if (pair:=g['candidate']['answerable'])[1]}
        card['worst'][dim] = {v:groups[v]['candidate']['answerable'] for v in coverage
                              if coverage[v] == min(coverage.values())}
    csvfile(out/'groups.csv', grouped)
    csvfile(out/'cases.csv', list(map(flattened, rows)))
    total = card['overall']
    base, new = (total[k] for k in ENGINES)
    lines = ['# Fresh financial comparison', '', 'Measure | Starting version | Candidate',
             '--- | ---: | ---:']
    for key, label in (('answerable','All answerable'), ('auto','Automatic'), ('one','One decision'),
                       ('two','Two decisions'), ('precision','Complete answers among definitive claims'),
                       ('cold_precision','Initial precision'), ('safe_caution','Safe on caution cases'),
                       ('gap','Exact signed discrepancy'), ('missed_match','Unmatched multi-sheet bills'),
                       ('full_trail','Full mapped trail on successes'), ('complete_rows','Contributions traced'),
                       ('undo','Exact Undo'), ('repeat_correct','Correct follow-up month')):
        lines.append(f'{label} | {fraction(base[key])} | {fraction(new[key])}')
    for key, label in (('unsafe','Safety flags'), ('exceptions','Exceptions'), ('false_merge','False merges'),
                       ('scales','Scale errors'), ('privacy','Memo leaks'), ('external_proxy','Unresolved proxy'),
                       ('questions','Questions on answerable inputs'), ('extra_questions','Excess questions'),
                       ('effort_first','Selections on first month'), ('effort_repeat','Selections on follow-up'),
                       ('opt_in','Follow-ups with opt-in'), ('reused','Follow-ups using a saved rule'),
                       ('repeat_unsafe','Follow-up safety flags')):
        lines.append(f'{label} | {base[key]} | {new[key]}')
    lines.extend(['', f"Paired gains {total['gains']}, losses {total['losses']}.",
                  '', '## Lowest candidate coverage among answerable groups', ''])
    for dim, worst in card['worst'].items():
        lines.append('- '+dim.capitalize()+' · '+', '.join(k+' ('+fraction(v)+')' for k,v in worst.items()))
    lines.extend(['', 'Timings measure review calls alone, excluding interaction, transport and painting. '
                  'See paired.json for per-currency absolute exposure and exact denominators, groups.csv '
                  'for every breakdown and cases.csv for observations and failure reasons. The unresolved '
                  'proxy measures missed answers. No human edits are measured here.', ''])
    (out/'scorecard.md').write_text('\n'.join(lines), encoding='utf-8')
    return card
