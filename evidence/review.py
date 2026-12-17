"""One local investigation per billing scope. No delivery or enforcement."""
from datetime import date
from fractions import Fraction

from lab.protocol import digest
from operations import transaction, get, put

from .ingest import check


TRANSITIONS = {
    ('open', 'start'): 'reviewing',
    ('reviewing', 'resolve'): 'resolved',
    ('resolved', 'reopen'): 'open',
}


def bps(numerator, denominator):
    if numerator is None or not denominator:
        return None
    return round(Fraction(numerator * 10000, denominator))


def measure(row, previous):
    plan = row['pick']
    quality = row.get('quality')
    bridge = row.get('bridge')
    adjusted = bridge['reference'] + bridge['volume'] if bridge else None
    if adjusted is not None and abs(adjusted) > 2**53-1:
        adjusted = None
    # A linked plan is an expectation for a matching next interval, never a payment.
    prior = None
    if (previous and previous['end'] == row['start'] and
            previous['requests'] == row['requests'] and
            previous['outcomes'] == row['outcomes'] and
            previous['owner'] == row['owner']):
        prior = previous['plan']
    return dict(actual=row['amount'], planned=plan['after'] + plan['fee'] if plan else None,
                fee=plan['fee'] if plan else None, volumeAdjusted=adjusted,
                variance=row['amount'] - adjusted if adjusted is not None else None,
                retryBps=bps(row['retries'], row['requests']),
                qualityDeltaBps=bps(quality['passed'] - quality['base'], quality['count'])
                if quality else None,
                reviewedPlan=prior, drift=row['amount']-prior if prior is not None else None)


def alerts(view, row, metrics):
    flags = []
    if view['totals']['statement_delta'] != '0':
        flags.append('Statement unmatched or missing')
    if not row['owner']:
        flags.append('Owner missing')
    if row['requests'] and (row['retries'] or 0) * 20 >= row['requests']:
        flags.append('Retries at least 5% of requests')
    if row.get('bridge') and metrics['volumeAdjusted'] is None:
        flags.append('Volume adjustment exceeds display precision')
    if metrics['volumeAdjusted'] is not None:
        adjusted = metrics['volumeAdjusted']
        if metrics['variance'] > 0 and metrics['variance'] * 10 >= adjusted:
            flags.append('Spend at least 10% above volume-adjusted reference'
                         if adjusted else 'Spend without a priced reference')
    if (metrics['drift'] or 0) > 0:
        flags.append('Spend above previous review plan')
    if row['pick']:
        flags.append('Review modeled opportunity')
    elif row['reasons']:
        flags.append('Change blocked')
    flags.extend(row['reasons'])
    return list(dict.fromkeys(flags))


def investigate(path, view, row, operation='show', version=None):
    check(operation in ('show', 'start', 'resolve', 'reopen'), 'Unknown review action.')
    scope = digest([view['workspace'], view['source'], view['currency'], row['scope'], row['id']])
    prefix = 'review-1:' + scope
    owner = row['owner'] or 'Unassigned'
    with transaction(path) as db:
        prior = get(db, prefix + ':plan:' + row['start'])
        metrics = measure(row, prior)
        signals = alerts(view, row, metrics)
        # A changed finding requires new review. An unrelated row revision only
        # invalidates the old browser token, leaving this scope's progress intact.
        finding = digest([row['start'], row['end'], owner, signals, metrics, row['pick']])
        case = get(db, prefix + ':active', {})
        seq = case.get('sequence', 0)
        if case.get('finding') != finding:
            case = {}
        status = case.get('status', 'open' if signals else 'quiet')
        due = case.get('due')
        if signals and not due:
            first = date.fromisoformat(view['recorded'][:10])
            due = date.fromordinal(min(date.max.toordinal(), first.toordinal() + 3)).isoformat()

        def token():
            return digest([scope, view['fingerprint'], finding, seq])

        if operation != 'show':
            check(version == token(), 'Review changed. Reopen this workflow.')
            check((status, operation) in TRANSITIONS, 'Action unavailable for this status.')
            status = TRANSITIONS[status, operation]
            seq += 1
            event = dict(status=status, finding=finding, sequence=seq, due=due, owner=owner,
                         asOf=view['current'], evidence=view['fingerprint'], metrics=metrics,
                         signals=signals)
            put(db, prefix + ':active', event)
            put(db, prefix + ':event:' + str(seq), event)
            if operation == 'start':
                put(db, prefix + ':plan:' + row['end'],
                    dict(end=row['end'], requests=row['requests'], owner=row['owner'],
                         outcomes=row['outcomes'], plan=metrics['planned']))
        action = {'open': 'Check the evidence and begin review.',
                  'reviewing': 'Compare the usage statement and close the review.',
                  'resolved': 'Review closed locally. Reopen if evidence changes.',
                  'quiet': 'No active review.'}[status]
        message = f'{owner} · {signals[0]} · {action}' if signals else action
        return dict(status=status, signals=signals, owner=owner, due=due, version=token(),
                    message=message, metrics=metrics)
