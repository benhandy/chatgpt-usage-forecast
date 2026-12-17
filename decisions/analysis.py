"""Comparable-window metrics in cents. Keep ratios exact until display."""
from fractions import Fraction as F
from .fixtures import COHORTS, fixture, records


def check(condition, message="Check the selected values."):
    if not condition:
        raise ValueError(message)


def integer(value, low=0, high=100000000):
    return type(value) is int and low <= value <= high


def validate(source):
    check(isinstance(source, dict) and source.keys() == fixture().keys() and
          source['currency'] == 'USD' and source['schema'] == 'northstar-1' and
          integer(source['budget'], 1), 'Expected northstar-1 with a USD budget in cents.')
    days = source['days']
    check(isinstance(days, list) and len(days) == 40, 'Expected May and June 1–20, in order.')
    for i, (day, expected) in enumerate(zip(days, fixture()['days']), 1):
        msg = f"Row {i} ({expected['date']})"
        check(isinstance(day, dict) and day.keys() == expected.keys() and
              day['date'] == expected['date'] and integer(day['successes']), msg + ': check date and successes.')
        for key, low, high in [('calls', 0, 100000), ('rates', 1, 1000)]:
            values = day[key]
            check(isinstance(values, list) and len(values) == len(COHORTS) and
                  all(integer(x, low, high) for x in values),
                  f'{msg}: {key} requires seven integers from {low} to {high}.')
    return source


def pct(delta, base):
    return round(10000 * F(delta, base)) if base else None  # basis points


def summarize(source):
    rows = list(records(source))
    through = len(source['days']) // 2
    totals, units = [], []
    for day in source['days']:
        totals.append(sum((n or 0)*r for n, r in zip(day['calls'], day['rates'])))
        units.append(day['successes'])
    covered = len(rows) == len(COHORTS)*through*2
    prior, spend = sum(totals[:through]), sum(totals[through:])
    old, new = sum(units[:through]), sum(units[through:])
    result = dict(prior=prior, spend=spend, old=old, new=new, complete=covered, through=through,
                  daily=totals[through:], coverage=[len(rows), len(COHORTS)*through*2],
                  growth=pct(spend-prior, prior) if covered else None)
    if covered and old and new:
        volume = round(F(prior*(new-old), old))
        result.update(volume=volume, efficiency=spend-prior-volume,
                      unitChange=pct(spend*old-prior*new, prior*new),
                      unit=round(F(spend*100, new)), oldUnit=round(F(prior*100, old)))
    return result


def spikes(source):
    """Independent daily screen. Require a dollar floor and a relative increase."""
    from statistics import median
    history = {}
    found = []
    for r in records(source):
        if '-06-' not in r['date']:
            continue
        prior = history.setdefault(r['id'], [])
        if len(prior) >= 7:
            typical = int(median(prior[-7:]))
            delta = r['amount'] - typical
            if typical and delta >= 2500 and 2*delta >= typical:
                found.append(dict(ref=r['ref'], workload=r['workload'], typical=typical,
                                  actual=r['amount'], delta=delta, series=prior[-7:]))
        prior.append(r['amount'])
    return found
