"""Weekly evidence, owner budgets and the private review queue."""
import hashlib
import json
from decimal import Decimal
from statistics import median

from forecast import DAY, amount, fmt, iso_day
from operations import get, put
from planner import number


def weekly(values, cutoff):
    """Pair weekdays and require both a relative and an absolute movement."""
    n = len(values)
    if n < 14:
        return dict(note="Insufficient evidence. Two complete weeks are required.", rows=[])
    before, after = values[-14:-7], values[-7:]
    past, now = sum(before)/7, sum(after)/7
    moves = [b-a for a, b in zip(before, after)]
    direction = 1 if now >= past else -1
    count = sum(direction*x >= max(20, a/5) for a, x in zip(before, moves))
    sustained = count >= 5 and abs(now-past) >= max(20, past/5)
    first = cutoff-7*DAY
    rows = []
    for i, (a, b) in enumerate(zip(before, after)):
        # Earlier occurrences of this weekday only. Do not train on later observations.
        history = values[n-14+i::-7][:8]
        spike = False
        expected = None
        if len(history) >= 3:
            expected = median(history)
            mad = median(abs(v-expected) for v in history)
            spike = b-expected >= max(50, expected/2, 3*mad)
        rows.append([str(first+i*DAY), number(a), number(b),
                     number(expected) if expected is not None else '—',
                     'Spike' if spike else '—'])
    delta = fmt(100*(now-past)/past, 1)+'%' if past else 'prior week zero'
    label = ('Sustained increase' if direction == 1 else 'Sustained decline') if sustained else 'No sustained change'
    note = (f"{label}. {number(past)} → {number(now)} credits/day ({delta}). "
            f"{count} of 7 weekday pairs moved materially in the same direction.")
    return dict(note=note, rows=rows, sustained=sustained,
                spikes=[row[0] for row in rows if row[-1] == 'Spike'],
                limited=any(row[3] == '—' for row in rows))


def label(x):
    if not isinstance(x, str) or not x.strip() or not x.isprintable() or len(x) > 100:
        raise ValueError("Use a nonempty label of up to 100 printable characters.")
    return x.strip()


def directory(path):
    if not path:
        return {}
    data = json.loads(path.read_text(encoding='utf-8'), parse_float=Decimal)
    if not isinstance(data, list):
        raise ValueError("Expected an array of team budgets.")
    result = {}
    for row in data:
        if not isinstance(row, dict):
            raise ValueError('Invalid budget row.')
        team = label(row['team'])
        owner = label(row['owner']) if row.get('owner') else None
        start, end = iso_day(row['start']), iso_day(row['end'])
        limit = amount(row['credits'], 'Budget')
        threshold = amount(row['threshold'], 'Threshold')
        if (team in result or team.casefold() == 'unallocated' or end < start
                or limit <= 0 or not 0 < threshold <= 100):
            raise ValueError('Check team uniqueness, dates, positive limits and threshold percentages.')
        result[team] = (owner, start, end, limit, threshold)
    return result


def queue(work, budgets, db):
    if not work.teams:
        return dict(departments=[], alerts=[], unassigned=None, unallocated=None)
    names = set().union(*(row.keys() for row in work.teams)) | set(budgets)
    departments, alerts = [], []
    unassigned = 0
    for name in sorted(names):
        daily = [row.get(name, 0) for row in work.teams]
        total = sum(daily)
        item = dict(team=name, total=number(total), owner=None, status='No active budget')
        budget = budgets.get(name)
        if budget:
            owner, start, end, limit, threshold = budget
            item['owner'] = owner
            if start <= work.cutoff-DAY <= end:
                if start < work.plan.start or end > work.plan.end:
                    raise ValueError("Active team budget must fall within the workspace cycle.")
                part = daily[(start-work.plan.start).days:]
                used = sum(part)
                pct = 100*used/limit
                item.update(start=str(start), end=str(end), limit=number(limit), used=number(used),
                            percent=fmt(pct, 1), threshold=number(threshold), status='Within threshold')
                if pct >= threshold:
                    item['status'] = 'Over budget' if used > limit else 'Threshold reached'
                    # One incident per budget, threshold and owner. Refresh replaces its preview.
                    key = hashlib.sha256(json.dumps([name, owner, str(start), str(end),
                                          str(limit), str(threshold)]).encode()).hexdigest()
                    state = get(db, 'issue:'+key, {'state': 'Open'})
                    if state['state'] == 'Snoozed' and state['until'] <= str(work.cutoff):
                        state = {'state': 'Open'}
                        put(db, 'issue:'+key, state)
                    preview = (f"{owner} · {name}\n{start} to {end} · Through {work.cutoff-DAY} UTC\n"
                               f"Recorded usage reached {number(used)} of {number(limit)} credits "
                               f"({fmt(pct, 1)}%). Your review threshold is {number(threshold)}%. "
                               "Please check which work will repeat before changing the plan.") if owner else None
                    alerts.append(dict(**item, id=key, **state, preview=preview))
        if not item['owner']:
            unassigned += total
        departments.append(item)
    alerts.sort(key=lambda a: (a['state'] != 'Open', -float(a['percent'].replace(',', ''))))
    return dict(departments=departments, alerts=alerts, unassigned=number(unassigned),
                unallocated=number(sum(row['Unallocated'] for row in work.teams)))


def publish(work, db, budgets):
    result = queue(work, budgets, db)
    result['week'] = weekly(work.values, work.cutoff)
    put(db, 'outbox', {a['id']: a['preview'] for a in result['alerts']
                       if a['preview'] and a['state'] == 'Open'})
    return result


def transition(work, db, budgets, key, state):
    active = queue(work, budgets, db)['alerts']
    if state not in ('Open', 'Acknowledged', 'Snoozed', 'Resolved') or not any(a['id'] == key for a in active):
        raise ValueError('Unknown alert or action.')
    record = dict(state=state)
    if state == 'Snoozed':
        record['until'] = str(work.cutoff + DAY)
    put(db, 'issue:'+key, record)
    return publish(work, db, budgets)
