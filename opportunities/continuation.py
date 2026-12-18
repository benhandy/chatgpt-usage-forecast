"""One more period of an already active intervention. Money is in micro-USD."""
from evidence.ingest import check
from . import advice, portfolio
from .engine import price, slower_rollout


def forecast(row, terms, action, percent, other, settings, preference, extra_fee=0):
    """Reprice one qualified action at the achieved share and every larger allowed share.

    The caller verifies implementation, complete original call counts, independent
    charges, current terms, permissions and coverage of the remaining cohort. This
    comparison cannot authorize a change. An unreachable result may describe the
    best positive partial reduction, never a recommendation to expand.
    """
    advice.validate(preference)
    excluded = portfolio.validate(dict(rows=[row]), settings)
    cap = terms['rollout']
    check(type(percent) is int and type(cap) is int and 0 <= percent <= cap <= 100)
    check(action in ('clean', 'route', 'both') and terms['independent']
          and (action == 'route' or terms['attested']))
    check(type(other) is int and type(extra_fee) is int and extra_fee >= 0)
    portfolio.exact(other)
    portfolio.exact(extra_fee)
    budget = preference['goal'] == 'budget'
    target = settings['budget'] - settings['reserve'] if preference['explicit'] else None
    slow = preference['slow']

    # Both alternatives start active. Prior fees and initial activation delays
    # do not recur. Every expansion incurs its new setup once, even under stress.
    steady = dict(terms, activationDays=0, routeFee=0, cleanFee=0)
    active = price(row, dict(steady, rollout=percent), action)
    current = portfolio.exact(other + active['after'])
    if target is not None:
        portfolio.exact(current - target)
    hold = dict(status='hold', percent=percent, current=current, bill=current,
                slowBill=current, slowPercent=percent, target=target, extra=0,
                benefit=0, previous=None, fee=0)
    if active['after'] > active['before']:
        return dict(hold, status='loss')
    if budget and current <= target:
        return hold
    if budget:
        hold['status'] = 'unreachable'
    ceiling = settings['ceiling']
    if row.get('id') in excluded or (ceiling is not None and extra_fee > ceiling):
        return hold

    prices = {percent: active}
    previous = dict(percent=percent, bill=current, slowBill=current)
    best = None
    for step in range(percent + 1, cap + 1):
        quote = price(row, dict(steady, rollout=step), action)
        prices[step] = quote
        switched = quote['routed'] - active['routed']
        removed = quote['skipped'] - active['skipped']
        if not switched + removed:
            continue
        if action == 'both' and not (quote['routed'] and quote['skipped']):
            continue
        # Only adoption beyond the achieved share can lag. Reprice that whole
        # cohort to preserve allowance, minimum and retry rounding boundaries.
        slower = percent + slower_rollout(dict(rollout=step - percent))['rollout']
        bill = portfolio.exact(other + quote['after'] + extra_fee)
        slow_bill = portfolio.exact(other + prices[slower]['after'] + extra_fee)
        net, slow_net = current - bill, current - slow_bill
        benefit = min(net, slow_net) if slow else net
        if benefit > 0:
            fits = budget and current - benefit <= target
            item = dict(action=action, percent=step, skipped=removed, routed=switched,
                        fee=extra_fee, net=net, slowNet=slow_net)
            # Apply the original adviser's ordering to incremental costs and
            # distinct calls. A retry never counts as additional exposure.
            order = advice.rank(dict(status='fit' if fits else 'save', choice=item,
                                     slow=slow, id=row.get('id')))
            if best is None or order < best[0]:
                best = order, dict(hold, status='expand' if fits or not budget else 'unreachable',
                                   percent=step, bill=bill, slowBill=slow_bill, slowPercent=slower,
                                   extra=switched + removed, benefit=net, previous=previous,
                                   fee=extra_fee)
        # Include losing steps. On identical cohorts (including slower adoption
        # when requested), rank prefers the first percentage, so the predecessor
        # of a winning step always differs in at least one required cohort.
        previous = dict(percent=step, bill=bill, slowBill=slow_bill)
    return best[1] if best else hold
