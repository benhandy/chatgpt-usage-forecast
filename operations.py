"""Local audit state. A single writer owns a complete read/validate/publish cycle."""
import hashlib
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from forecast import DAY


def utc():
    return datetime.now(timezone.utc)


def identity(args):
    mode = 'demo' if args.demo else 'replay' if args.as_of else 'current'
    origin = ('fictional' if args.demo else 'api:' + os.getenv('CHATGPT_WORKSPACE_ID', '')
              if args.api else str(args.csv.resolve()))
    plan = '' if args.demo else str(args.plan.resolve())
    digest = hashlib.sha256(json.dumps([origin, plan]).encode()).hexdigest()[:20]
    return f'{mode}-{digest}'


def state_path(args):
    return Path('private') / 'forecast' / (identity(args) + '.sqlite3')


@contextmanager
def transaction(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=15)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
            yield db


def get(db, key, default=None):
    row = db.execute('SELECT value FROM state WHERE key=?', (key,)).fetchone()
    return json.loads(row[0]) if row else default


def put(db, key, value):
    db.execute('INSERT OR REPLACE INTO state VALUES (?,?)', (key, json.dumps(value, default=str)))


def sync(path, reader, publish, *, context=None):
    # Issue a monotonic ticket without holding SQLite's writer across network I/O.
    with transaction(path) as db:
        ticket = get(db, 'issued', 0) + 1
        put(db, 'issued', ticket)
    failure = None
    try:
        work = reader()
        fingerprint = hashlib.sha256(repr((work, context)).encode()).hexdigest()
    except Exception as err:
        failure = err
    with transaction(path) as db:
        status = get(db, 'status', {})
        if ticket < get(db, 'completed', 0):
            if failure:
                raise failure
            if not status.get('error') and get(db, 'fingerprint') == fingerprint:
                return work, get(db, 'publication'), status
            raise ValueError('Refresh superseded by a newer attempt.')
        put(db, 'completed', ticket)
        status.update(attempt=utc().isoformat(), error=None)
        db.execute("SAVEPOINT publication")
        try:
            if failure:
                raise failure
            prior = get(db, 'snapshot', {})
            values = [str(v) for v in work.values]
            same = prior.get('terms') == work.terms()
            revised = sum(a != b for a, b in zip(values, prior['values'])) if same else 0
            result = publish(work, db)
            status.update(success=utc().isoformat(), source=work.label, through=str(work.cutoff - DAY),
                          days=len(values), revisions=revised, rollover=bool(prior and not same))
            put(db, 'fingerprint', fingerprint)
            put(db, 'publication', result)
            put(db, 'snapshot', dict(terms=work.terms(), values=values))
        except Exception as err:
            db.execute("ROLLBACK TO publication")
            failure = err
            status['error'] = str(err)[:180] if isinstance(err, ValueError) else type(err).__name__
        put(db, 'status', status)
    if failure:
        raise failure
    return work, result, status
