"""Exact, bounded evidence for a bill. All arithmetic uses integer trillionths."""
from collections import defaultdict

from evidence.ingest import display

DAY_LIMIT = 8


def daily(entries):
    """Keep the largest represented days, then put them in calendar order."""
    ranked = sorted(entries.items(), key=lambda pair: (-pair[1][0], pair[0]))
    shown, tail = ranked[:DAY_LIMIT], ranked[DAY_LIMIT:]
    return dict(entries=[dict(date=day.isoformat(), amount=display(value), count=count)
                         for day, (value, count) in sorted(shown)],
                rest=display(sum(value for _, (value, _) in tail)), omitted=len(tail))


def enrich(result, providers, seen):
    # Group the already checked, distinct charges. Never expose the original rows.
    by_day = defaultdict(dict)
    for day, alias, amount in seen:
        days = by_day[alias]
        total, count = days.get(day, (0, 0))
        days[day] = total + amount, count + 1
    first = result['providers']
    result['leadGap'] = (display(providers[first[0]['name']] - providers[first[1]['name']])
                         if len(first) > 1 else None)
    for row in first:
        row.update(daily(by_day[row['name']]))
