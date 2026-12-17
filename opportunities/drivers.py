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


def explain(current, earlier, start, prior_start):
    """Match exact aliases and observed calendar offsets only.

    An absent alias contributes its signed amount to the ledger bridge. Its
    missing side stays null. A missing observation is never a measured zero.
    """
    shift = start.weekday() != prior_start.weekday()
    rows = []
    for name in sorted(current.keys() | earlier.keys()):
        now, right = current.get(name, (None, {}))
        prior, left = earlier.get(name, (None, {}))
        change = (now or 0) - (prior or 0)
        pairs = []
        if not shift:
            for offset in sorted(left.keys() & right.keys()):
                prev_date, old = left[offset]
                new_date, new = right[offset]
                pairs.append(dict(date=new_date, earlier=prev_date, prior=display(old),
                                  now=display(new), delta=display(new - old)))
        rows.append((change, dict(name=name, prior=None if prior is None else display(prior),
                                  now=None if now is None else display(now),
                                  delta=display(change), pairs=pairs)))
    up = sum(d for d, _ in rows if d > 0)
    down = -sum(d for d, _ in rows if d < 0)
    return dict(delta=display(up - down), increases=display(up), decreases=display(down),
                weekdayShift=shift, rows=[row for _, row in sorted(rows, key=lambda r: -r[0])])
