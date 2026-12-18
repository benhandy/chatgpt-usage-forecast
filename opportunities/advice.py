"""Choose a single intervention on a fresh strict book. Other charges stay fixed."""
from evidence.ingest import check
from .engine import price, slower_rollout
from .portfolio import exact


def validate(preference):
    check(isinstance(preference, dict) and preference.keys() == {'goal', 'slow', 'explicit'}
          and preference['goal'] in ('budget', 'savings')
          and type(preference['slow']) is bool and type(preference['explicit']) is bool
          and (preference['explicit'] or preference['goal'] == 'savings'),
          'Check the goal, budget and adoption setting.')


def _benefit(item, slow):
    return min(item['net'], item['slowNet']) if slow else item['net']


def _priority(status, item, slow, key):
    # Cleanup and switching have disjoint original calls. A fallback adds an
    # attempt, never another changed call. Rank the planned intervention.
    affected = item['skipped'] + item['routed']
    effort = affected, item['routed'], item['fee']
    tie = item['percent'], key, item['action']
    if status == 'fit':
        return 0, *effort, -item['net'], *tie
    if status == 'keep':
        return 2, key
    return 1, -_benefit(item, slow), *effort, *tie


def rank(advice):
    """The same ordering applies within and across independent records."""
    return _priority(advice['status'], advice['choice'], advice['slow'], advice['id'])


def _result(item, total, target):
    bill = exact(total - item['net'])
    slower = exact(total - item['slowNet'])
    for value in item.values():
        if type(value) is int:
            exact(value)
    return dict(item, bill=bill, slowBill=slower,
                gap=None if target is None else exact(bill - target),
                slowGap=None if target is None else exact(slower - target))


def _steps(row, action, slow):
    """Settle the whole grid, retaining the first percent for each distinct cohort."""
    terms = row['assumptions']
    prices = []
    cohort = None
    for percent in range(terms['rollout'] + 1):
        current = dict(terms, rollout=percent)
        item = price(row, current, action)
        prices.append(item)
        # This level has already been independently settled on the same grid.
        achieved = slower_rollout(current)['rollout']
        stress = prices[achieved]
        item.update(percent=percent, slowPercent=achieved, slowNet=stress['net'])
        counts = item['skipped'], item['routed']
        if slow:
            counts += stress['skipped'], stress['routed']
        if counts == cohort:
            continue
        cohort = counts
        if percent:
            yield item, prices[percent - 1]


def recommend(view, row, settings, preference):
    """Use rows from service.book and settings checked once by portfolio.validate."""
    check(view.get('policy') == 'strict-v1' and 'selection' not in view)
    validate(preference)
    key, total = row['id'], view['amount']
    target = settings['budget'] - settings['reserve'] if preference['explicit'] else None
    budget = preference['goal'] == 'budget'
    slow = preference['slow']
    ceiling = settings['ceiling']
    context = dict(id=key, target=target, goal=preference['goal'], slow=slow)

    def keep(reason, even=False):
        hold = dict(action='hold', before=row['amount'], after=row['amount'], fee=0,
                    percent=0, net=0, slowPercent=0, slowNet=0, skipped=0, routed=0, fallbacks=0)
        return dict(context, status='keep', reason=reason, breakEven=even,
                    choice=_result(hold, total, target), previous=None)

    if (view['totals']['statement_delta'] != '0' or
            view['coverage']['represented'] < view['coverage']['days']):
        return keep('evidence')
    if budget and total <= target:
        return keep('met')
    if key in settings['exclude']:
        return keep('excluded')
    if not row.get('assumptions'):
        return keep('evidence')

    # Strict plans establish permissions, including unprofitable cap prices.
    # Neither the cap winner nor a blocked projection defines the search.
    best = None
    over_fee = lost_slow = even = False
    for plan in row['plans']:
        action = plan['action']
        if action == 'hold':
            continue
        if (plan['net'] == 0 and (plan['skipped'] or plan['routed'])
                and (ceiling is None or plan['fee'] <= ceiling)):
            even = True
        for item, previous in _steps(row, action, slow):
            if action == 'both' and not (item['routed'] and item['skipped']):
                continue
            if item['net'] <= 0:
                continue
            benefit = _benefit(item, slow)
            if ceiling is not None and item['fee'] > ceiling:
                over_fee |= benefit > 0
                continue
            if benefit <= 0:
                lost_slow = True
                continue
            status = 'save'
            if budget:
                status = 'fit' if total - benefit <= target else 'partial'
            order = _priority(status, item, slow, key)
            if best is None or order < best[0]:
                best = order, status, item, previous

    if best:
        _, status, item, previous = best
        return dict(context, status=status, reason=status, choice=_result(item, total, target),
                    previous=_result(previous, total, target))
    if row.get('projection'):
        return keep('quality')
    if len(row['plans']) == 1:
        return keep('evidence')
    if over_fee:
        return keep('ceiling')
    if lost_slow:
        return keep('slow')
    return keep('cap' if row['assumptions']['rollout'] < 100 else 'cost', even)
