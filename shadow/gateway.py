"""Local-only gateway simulator. No provider requests, real routing or user settings."""
import json
from datetime import datetime, timezone

from operations import transaction
from .policy import MAX_MONEY, check, decision, identifier
from .registry import clock, digest, effective, encode, latest

LEASE_SECONDS = 300
FLAGS = ('protected', 'duplicate', 'routable')


def _active(db, scope, version, evidence, stamp):
    identifier(evidence)
    current, receipt, status, _ = latest(db, scope)
    if type(version) is not int or version != current:
        return None
    if effective(receipt, status, stamp, evidence) != 'active':
        return None
    return receipt['spec']


def _lookup(db, scope, key, stamp):
    db.execute('''CREATE TABLE IF NOT EXISTS shadow_calls (
        scope TEXT, id TEXT, period TEXT, request TEXT, amount INTEGER, until INTEGER,
        details TEXT, PRIMARY KEY(scope,id))''')
    db.execute('CREATE INDEX IF NOT EXISTS bill_period ON shadow_calls(scope,period)')
    row = db.execute('SELECT request, details FROM shadow_calls WHERE scope=? AND id=?',
                     (scope, identifier(key))).fetchone()
    if row is None:
        return None, None
    result = json.loads(row[1])
    if result['status'] == 'held' and result['until'] <= stamp:
        result['status'] = 'expired'
    return row[0], result


def reserve(path, scope, version, evidence, event, *, now=None):
    """Replay a trusted event against a server-specified scope. Amount is a maximum in USD micros."""
    check(isinstance(event, dict) and event.keys() == {'scope', 'id', 'amount', *FLAGS})
    check(all(type(event[k]) is bool for k in FLAGS))
    amount = event['amount']
    check(type(amount) is int and 0 <= amount <= MAX_MONEY)
    if identifier(event['scope']) != identifier(scope):
        return dict(decision='unsupported', reason='Scope mismatch')
    with transaction(path) as db:
        stamp = clock(now)
        spec = _active(db, scope, version, evidence, stamp)
        if spec is None:
            return dict(decision='unsupported', reason='No matching active rule and current evidence')
        key = event['id']
        request = digest([version, evidence, event])
        prior, result = _lookup(db, scope, key, stamp)
        if result:
            check(prior == request, 'Event ID already used for different inputs.')
            return result
        period = datetime.fromtimestamp(stamp, timezone.utc).strftime('%Y-%m')
        total = db.execute('''SELECT COALESCE(SUM(amount),0) FROM shadow_calls
                              WHERE scope=? AND period=? AND (until IS NULL OR until>?)''',
                           (scope, period, stamp)).fetchone()[0]
        label = decision(spec, reserved=total+amount, **{k: event[k] for k in FLAGS})
        hold = label not in ('would-limit', 'would-suppress')
        reserved = amount if hold else 0
        check(total + reserved <= MAX_MONEY, 'Period total outside supported range.')
        until = stamp + LEASE_SECONDS if hold else None
        result = dict(id=key, period=period, version=version, decision=label, reserved=reserved,
                      status='held' if hold else 'excluded', until=until)
        db.execute('INSERT INTO shadow_calls VALUES (?,?,?,?,?,?,?)',
                   (scope, key, period, request, reserved, until, encode(result)))
        return result


def finish(path, scope, version, evidence, key, actual=None, *, now=None):
    """Settle an existing hold in its originating month. Passing None cancels it."""
    with transaction(path) as db:
        stamp = clock(now)
        check(_active(db, scope, version, evidence, stamp), 'Rule changed. Reservation cannot settle.')
        _, result = _lookup(db, scope, key, stamp)
        check(result and result['version'] == version, 'No matching reservation.')
        check(actual is None or type(actual) is int and 0 <= actual <= result['reserved'],
              'Settlement exceeds reserved amount or is invalid.')
        if 'actual' in result:
            check(result['actual'] == actual, 'Conflicting settlement.')
            return result
        check(result['status'] == 'held', 'No open reservation.')
        result.update(status='cancelled' if actual is None else 'settled', actual=actual, until=None)
        db.execute('UPDATE shadow_calls SET amount=?, until=NULL, details=? WHERE scope=? AND id=?',
                   (actual or 0, encode(result), scope, key))
        return result
