"""Versioned local shadow rules. The caller supplies a freshly computed server offer."""
import hashlib
import json
import secrets
import time

from operations import transaction
from .policy import check, identifier, replay, validate

FORMAT = 'shadow-1'
PREVIEW_SECONDS = 900
RULE_SECONDS = 7 * 86400


def clock(now):
    return int(time.time()) if now is None else now


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def decode(raw, scope, status):
    receipt = json.loads(raw)
    if status == 'none':
        check(receipt is None, 'Rule receipt failed integrity check.')
    else:
        check(isinstance(receipt, dict) and receipt.get('spec', {}).get('scope') == scope
              and receipt.get('digest') == digest({k: v for k, v in receipt.items() if k != 'digest'}),
              'Rule receipt failed integrity check.')
    return receipt


def latest(db, scope):
    db.execute('''CREATE TABLE IF NOT EXISTS shadow_events (
        scope TEXT, version INTEGER, operation TEXT, at INTEGER,
        receipt TEXT, status TEXT, quote TEXT, PRIMARY KEY(scope,version))''')
    row = db.execute('''SELECT version,receipt,status,quote FROM shadow_events
                        WHERE scope=? ORDER BY version DESC LIMIT 1''', (identifier(scope),)).fetchone()
    if not row:
        return 0, None, 'none', None
    version, receipt, status, quote = row
    return version, decode(receipt, scope, status), status, quote


def effective(receipt, status, now, evidence):
    if receipt:
        check(receipt.get('schema') == FORMAT, 'Incompatible rule receipt. Use the original version.')
        if receipt['ruleUntil'] <= now:
            return 'expired'
        if evidence is not None and receipt['spec']['evidence'] != evidence:
            return 'stale'
    return status


def view(db, scope, now, evidence):
    version, receipt, status, _ = latest(db, scope)
    status = effective(receipt, status, now, evidence)
    if receipt and evidence is not None and receipt['spec']['evidence'] != evidence:
        receipt = None
    history = []
    for step, op, stamp, raw, original in db.execute(
            '''SELECT version, operation, at, receipt, status FROM shadow_events
               WHERE scope=? ORDER BY version DESC LIMIT 50''', (scope,)):
        r = decode(raw, scope, original) or {}
        history.append(dict(version=step, operation=op, at=stamp, status=original,
                            ruleVersion=r.get('version'), ruleUntil=r.get('ruleUntil')))
    return dict(version=version, status=status, receipt=receipt, history=history,
                canRollback=status in ('active', 'paused'))


def state(path, scope, evidence=None, *, now=None):
    with transaction(path) as db:
        return view(db, scope, clock(now), evidence)


def preview(path, spec, *, now=None, review=None):
    spec = validate(spec)
    with transaction(path) as db:
        stamp = clock(now)
        version, receipt, status, _ = latest(db, spec['scope'])
        check(effective(receipt, status, stamp, spec['evidence']) != 'active',
              'Pause the active shadow rule first.')
        return quote(db, spec, version, stamp, FORMAT, review=review)


def _quote_key(token, review):
    # Keep existing quotes valid. A rule reviewed inside a plan also binds
    # that context, even if an independent review would yield the same rule.
    return digest(token if review is None else [token, review])


def quote(db, spec, version, stamp, schema, *, review=None):
    """Commit only a digest. The caller rebuilds the exact quote before activation."""
    db.execute('''CREATE TABLE IF NOT EXISTS shadow_quotes (
        id TEXT PRIMARY KEY, version INTEGER, offer TEXT, expires INTEGER, until INTEGER)''')
    db.execute('DELETE FROM shadow_quotes WHERE expires<=?', (stamp,))
    token = secrets.token_hex(24)
    expires, until = stamp + PREVIEW_SECONDS, stamp + RULE_SECONDS
    db.execute('INSERT INTO shadow_quotes VALUES (?,?,?,?,?)',
               (_quote_key(token, review), version, digest([schema, spec]), expires, until))
    return dict(token=token, expires=expires, version=version, ruleUntil=until, spec=spec)


def record(db, scope, version, stamp, operation, receipt, status, quote=None):
    db.execute('INSERT INTO shadow_events VALUES (?,?,?,?,?,?,?)',
               (scope, version, operation, stamp, encode(receipt), status, quote))


def approve(path, spec, token, *, now=None, review=None):
    spec = validate(spec)
    scope = spec['scope']
    check(isinstance(token, str) and len(token) == 48, 'Invalid preview token.')
    key = _quote_key(token, review)
    with transaction(path) as db:
        stamp = clock(now)
        version, previous, status, last = latest(db, scope)
        if key == last and previous['spec'] == spec:
            return view(db, scope, stamp, spec['evidence'])
        until = consume(db, key, spec, version, stamp, FORMAT)
        activate(db, spec, version, stamp, until, key, review=review)
        return view(db, scope, stamp, spec['evidence'])


def consume(db, key, spec, version, stamp, schema):
    stale = 'Preview expired or changed. Review the latest evidence.'
    check(db.execute("SELECT 1 FROM sqlite_master WHERE name='shadow_quotes'").fetchone(), stale)
    row = db.execute('SELECT version, offer, expires, until FROM shadow_quotes WHERE id=?', (key,)).fetchone()
    check(row and row[0] == version and row[1] == digest([schema, spec]) and row[2] > stamp, stale)
    db.execute('DELETE FROM shadow_quotes WHERE id=?', (key,))
    return row[3]


def activate(db, spec, version, stamp, until, key=None, *, portfolio=None, review=None):
    """Append a replay in the caller's write transaction."""
    scope = spec['scope']
    current, previous, status, _ = latest(db, scope)
    check(current == version, 'Rule changed. Preview again.')
    prior_status = effective(previous, status, stamp, spec['evidence'])
    check(prior_status != 'active', 'Conflicting active shadow rule.')
    receipt = dict(schema=FORMAT, mode='shadow', spec=spec, version=version+1, at=stamp,
                   ruleUntil=until, replay=replay(spec),
                   previous=previous['version'] if prior_status == 'paused' else None)
    if portfolio is not None:
        receipt['portfolio'] = portfolio
    if review is not None:
        receipt['memberReview'] = digest(review)
    receipt['digest'] = digest(receipt)
    record(db, scope, version+1, stamp, 'approve', receipt, 'active', key)
    return receipt


def change(path, scope, version, operation, evidence=None, *, now=None):
    with transaction(path) as db:
        stamp = clock(now)
        transition(db, scope, version, operation, evidence, stamp)
        return view(db, scope, stamp, evidence)


def transition(db, scope, version, operation, evidence, stamp):
    current, receipt, status, _ = latest(db, scope)
    check(type(version) is int and version == current, 'Rule changed. Refresh before editing.')
    status = effective(receipt, status, stamp, evidence)
    check(status in ('active', 'paused'), 'No current rule to update.')
    if operation == 'pause':
        check(status == 'active', 'Rule is already paused.')
        status = 'paused'
    else:
        check(operation == 'rollback', 'Unsupported rule action.')
        prior = receipt['previous']
        # Portfolio rollback must not enable a rule that was paused before
        # approval, even if an owner rolls back just one member individually.
        restore = 'paused' if 'portfolio' in receipt or 'memberReview' in receipt else 'active'
        receipt = None
        if prior:
            row = db.execute('SELECT receipt FROM shadow_events WHERE scope=? AND version=?',
                             (scope, prior)).fetchone()
            candidate = decode(row[0], scope, 'active')
            if effective(candidate, 'active', stamp, evidence) == 'active':
                receipt = candidate
        status = restore if receipt else 'none'
    record(db, scope, current+1, stamp, operation, receipt, status)
