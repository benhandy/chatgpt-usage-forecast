"""Versioned rules change presentation only. Amounts are integer cents."""
from fractions import Fraction
from .analysis import check, integer
from .fixtures import records

TEAMS = ('Product', 'Service')
PEOPLE = ('Alex Kim', 'Sam Ellis')
DEFAULT_RULE = dict(mode='Fixed', product=50, service=50, effective=1)


def allocate(source, rule):
    rows = list(records(source))
    result = dict(direct=0, allocated=0, shared=0, unassigned=0, Product=0, Service=0)
    weights = {}
    if rule is not None:
        check(isinstance(rule, dict) and rule.keys() == DEFAULT_RULE.keys() and rule['mode'] in ('Measured', 'Fixed')
              and integer(rule['effective'], 1, 30) and
              all(integer(rule[k], 0, 10000) for k in ('product', 'service')), 'Invalid weights or date.')
    for r in rows:
        if '-06-' in r['date'] and r['department'] in TEAMS:
            pair = weights.setdefault(r['date'], [0, 0])
            pair[TEAMS.index(r['department'])] += r['calls']
    for r in rows:
        r['split'] = {}
        if '-06-' not in r['date']:
            continue
        dept, amount = r['department'], r['amount']
        if dept in TEAMS:
            result['direct'] += amount
            result[dept] += amount
        elif dept == 'Unassigned':
            result['unassigned'] += amount
        elif not rule or int(r['date'][-2:]) < rule['effective']:
            result['shared'] += amount
        else:
            pair = weights[r['date']] if rule['mode'] == 'Measured' else [rule['product'], rule['service']]
            if not sum(pair):
                result['shared'] += amount
                continue
            first = round(Fraction(amount*pair[0], sum(pair)))
            r['split'] = dict(zip(TEAMS, (first, amount-first)))
            for team, cost in r['split'].items():
                result[team] += cost
            result['allocated'] += amount
    return dict(rows=rows, totals=result)


DEFAULT_LIMITS = {'Company': 400000, 'Product': 500000, 'Service': None, 'Alex Kim': None,
                  'Sam Ellis': None, 'Service key': None}


def limits(source, rules):
    check(isinstance(rules, dict) and rules.keys() == DEFAULT_LIMITS.keys() and integer(rules['Company'], 1) and
          all(v is None or integer(v, 1) for v in rules.values()), 'Set a positive company limit and valid overrides.')
    rows = [r for r in records(source) if '-06-' in r['date']]
    results = []
    for name, team in zip((*PEOPLE, 'Service key'), (*TEAMS, 'Shared')):
        scopes = [name] if team == 'Shared' else [name, team, 'Company']
        winner = next((k for k in scopes if rules[k] is not None), None)
        bound = rules.get(winner)
        total, crossed = 0, None
        for r in rows:
            if r['owner'] == name:
                total += r['amount']
                if bound and total >= bound and not crossed:
                    crossed = r['date']
        results.append(dict(owner=name, spend=total, scope=winner, limit=bound, crossed=crossed))
    return results
