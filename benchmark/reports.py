"""Paired, unweighted per-bundle measures. Preserve denominators."""
from collections import Counter, defaultdict
from decimal import Decimal


def success(out):
    return (out['disposition'] == 'auto' and out['correct'] or
            out['disposition'] == 'one' and out['recovered'])


def summary(rows, engine):
    answers = [case[engine] for case in rows]
    counts = Counter(x['disposition'] for x in answers)
    auto = sum(x['correct'] and x['disposition'] == 'auto' for x in answers)
    recovered = sum(x['recovered'] and x['disposition'] == 'one' for x in answers)
    precision = sum(x['correct'] and x['definitive'] for x in answers)
    issues, misses = Counter(), Counter()
    errors, due_errors = defaultdict(list), defaultdict(list)
    for x in answers:
        issues.update(set(x['issues']))
        misses.update(set(x['misses']))
        if x['issues'] and x['error'] is not None:
            errors[x['currency']].append((Decimal(x['error']), x['id']))
        if x.get('due_error') is not None:
            due_errors[x['currency']].append((Decimal(x['due_error']), x['id']))
    due_impact = {code: dict(cases=len(values), absolute=str(sum(v for v, _ in values)),
                             worst=str(max(values)[0]), case=max(values)[1])
                  for code, values in due_errors.items()}
    impact = {}
    for code, values in errors.items():
        worst, where = max(values)
        impact[code] = dict(cases=len(values), absolute=str(sum(v for v, _ in values)),
                            worst=str(worst), case=where,
                            zero_delta=sum(v == 0 for v, _ in values))
    return dict(n=len(rows), coverage=[auto, counts['auto']],
                precision=[precision, sum(x['definitive'] for x in answers)],
                recovery=[recovered, counts['one']],
                combined=[auto + recovered, counts['auto'] + counts['one']],
                external=[sum(bool(x['external']) for x in answers), counts['auto'] + counts['one']],
                safety_cases=sum(bool(x['issues']) for x in answers), issues=issues, misses=misses,
                questions=sum(x['questions'] for x in answers),
                gaps=sum(bool(x['gap']) for x in answers), impact=impact, due_impact=due_impact,
                same_total_composition=sum(x['same_amount'] and 'composition' in x['issues']
                                           for x in answers),
                undos=sum(bool(x['undo']) for x in answers),
                exceptions=sum(bool(x.get('exceptions')) for x in answers))


def compare(rows, other):
    paired = [(row['candidate'], row[other]) for row in rows]
    return dict(wins=sum(success(a) and not success(b) for a, b in paired),
                losses=sum(success(b) and not success(a) for a, b in paired),
                new_unsafe=sum(bool(a['issues']) and not b['issues'] for a, b in paired),
                removed_unsafe=sum(bool(b['issues']) and not a['issues'] for a, b in paired))


def report(rows, engines):
    def block(subset):
        scores = {key: summary(subset, key) for key in engines}
        scores['paired'] = {key: compare(subset, key) for key in engines if key != 'candidate'}
        return scores

    result = {'overall': block(rows)}
    for field in ('split', 'family', 'design', 'format', 'mix', 'mode', 'disposition'):
        groups = defaultdict(list)
        for row in rows:
            groups[row['case'][field]].append(row)
        result[field] = {key: block(subset) for key, subset in groups.items()}
    result['family_macro'] = {}
    for engine in engines:
        macro = {}
        for field in ('coverage', 'precision', 'recovery', 'combined', 'external'):
            all_rates = {family: sub[engine][field] for family, sub in result['family'].items()}
            rates = {k: a / b for k, (a, b) in all_rates.items() if b}
            if rates:
                worst = (max if field == 'external' else min)(rates.values())
                macro[field] = dict(mean=sum(rates.values()) / len(rates), defined=len(rates),
                                    worst=[k for k, v in rates.items() if v == worst])
            else:
                macro[field] = None
        result['family_macro'][engine] = macro
    return result
