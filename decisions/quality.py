"""Synthetic paired checks on a fixed triage dataset. No prompt content."""
from math import ceil

FLOOR = 95
CEILING = 450


def run(model, fails=(), critical=(), latency=280):
    return dict(model=model, dataset='inbox-v3', evaluator='review-v2', workload='Triage',
                cases={f'T{i:02}': dict(passed=i not in fails, critical=i in critical,
                                       ms=latency + (i*17) % 60) for i in range(1, 41)})


def compare(base, candidate):
    a, b = base['cases'], candidate['cases']
    paired = sorted(a.keys() & b.keys())
    reasons = []
    if any(base[k] != candidate[k] for k in ('dataset', 'evaluator', 'workload')):
        reasons.append('Incompatible evaluation')
    if a.keys() != b.keys() or len(paired) < 40:
        reasons.append('Missing pairs or fewer than 40 cases')
    details = []
    for name in paired:
        details.append(dict(id=name, before=a[name]['passed'], after=b[name]['passed'],
                            critical=b[name]['critical'], ms=b[name]['ms']))
    def score(rows):
        return sum(rows[k]['passed'] for k in paired)
    def p95(rows):
        return sorted(rows[k]['ms'] for k in paired)[ceil(.95*len(paired))-1] if paired else None
    if score(b)*100 < FLOOR*len(paired):
        reasons.append('Below quality floor')
    if any(d['critical'] for d in details):
        reasons.append('Critical failure')
    if paired and p95(b) > CEILING:
        reasons.append('Latency above ceiling')
    return dict(model=candidate['model'], cases=details, count=len(paired), missing=len(a.keys() ^ b.keys()),
                base=score(a), passed=score(b), before=p95(a), latency=p95(b), reasons=reasons,
                dataset=base['dataset'], evaluator=base['evaluator'], floor=FLOOR, ceiling=CEILING)


def evaluations(case):
    base = run('Atlas')
    return [dict(compare(base, run('Swift', (12, 16, 19) if case == 'Quality failure' else (12,))), rate=3),
            dict(compare(base, run('Lite', (1, 7, 12, 22, 36), (7,), 430)), rate=1)]
