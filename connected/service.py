"""A private cache of projections. Raw packages never enter SQLite."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import sqlite3
import stat
import time

from evidence.ingest import check
from .analysis import analyze, compare
from .registry import Registry, TOKEN, BUDGET, matches, digest

LIFETIME = 900
MAX_REVIEWS = 64
PIPED_TTL = 3600


def fingerprint(content):
    return digest(content.encode('ascii'))


@contextmanager
def transaction(registry):
    path = registry.path.with_name('.' + registry.path.name + '.reviews')
    # The owner-only directory is the trust boundary, including journal files.
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        st = os.fstat(fd)
        check(stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid() and not st.st_mode & 0o077 and st.st_nlink == 1)
    finally:
        os.close(fd)
    db = sqlite3.connect(path, timeout=3)
    db.row_factory = sqlite3.Row
    try:
        db.executescript("""
        PRAGMA secure_delete=ON;
        CREATE TABLE IF NOT EXISTS sources(name TEXT PRIMARY KEY, policy TEXT, revision INTEGER,
          fingerprint TEXT, through TEXT, expires INTEGER, summary TEXT);
        CREATE TABLE IF NOT EXISTS handles(id TEXT PRIMARY KEY, name TEXT, expires INTEGER,
          comparison TEXT, grant_hash TEXT UNIQUE, stage TEXT);
        CREATE TABLE IF NOT EXISTS retries(id TEXT PRIMARY KEY, salt TEXT);
        CREATE TABLE IF NOT EXISTS audit(at INTEGER, event TEXT);
        BEGIN IMMEDIATE;
        """)
        now = int(time.time())
        db.execute('DELETE FROM handles WHERE expires<=?', (now,))
        db.execute("UPDATE sources SET summary=NULL WHERE expires<=?", (now,))
        yield db, now
        db.execute('DELETE FROM retries WHERE id NOT IN (SELECT id FROM handles)')
        registry.verify_reads()
        if registry.deadline is not None:
            check(time.time() < registry.deadline)
        db.commit()
    finally:
        db.close()


def audit(db, now, event):
    db.execute('INSERT INTO audit VALUES (?,?)', (now,event))
    db.execute('DELETE FROM audit WHERE rowid <= (SELECT MAX(rowid)-100 FROM audit)')


def snapshot(db, registry, name, now, incoming=None):
    rule = registry.sources[name]
    row = db.execute('SELECT * FROM sources WHERE name=?',(name,)).fetchone()
    if incoming is None and 'file' not in rule:
        check(row is not None and row['policy'] == registry.key and row['expires'] > now and row['summary'])
        return row
    package, signature = registry.load(name, incoming)
    revision = package['revision']
    if row:
        check(revision > row['revision'] or (revision == row['revision'] and signature == row['fingerprint']))
        check(package['through'] >= row['through'])
    if row and row['policy'] == registry.key and signature == row['fingerprint'] and row['summary']:
        return row
    summary = analyze(package, rule)
    if incoming is not None and row and row['summary']:
        # An incomplete replacement cannot displace a tested snapshot.
        check(summary['status'] != 'partial' or summary['metrics'])
    encoded = json.dumps(summary, allow_nan=False)
    check(len(encoded) < 32000)
    db.execute('DELETE FROM handles WHERE name=?',(name,))
    db.execute('INSERT OR REPLACE INTO sources VALUES (?,?,?,?,?,?,?)',
               (name,registry.key,revision,signature,package['through'],now+PIPED_TTL,encoded))
    audit(db, now, 'validated')
    return db.execute('SELECT * FROM sources WHERE name=?',(name,)).fetchone()


def describe(rule, name, row):
    return dict(source=name, period=rule['period'], kind=rule['kind'], metrics=rule['metrics'],
                revision=row['revision'] if row else None, through=row['through'] if row else None,
                coverage='operator stated' if row else 'unavailable')


def prepare(db, registry, now, name, comparison=None, incoming=None):
    row = snapshot(db, registry, name, now, incoming)
    # The producer may lose the response after a successful atomic write.
    # Retry the receipt, without storing the handle itself or extending its life.
    if incoming is not None:
        previous = db.execute('SELECT salt FROM retries JOIN handles USING(id) WHERE name=?',
                              (name,)).fetchone()
        salt = previous['salt'] if previous else secrets.token_hex(32)
        token = fingerprint(salt + row['fingerprint'] + registry.key)[:32]
        if previous:
            return retrieve(db,registry,now,token,row)
        db.execute('INSERT INTO retries VALUES (?,?)',(fingerprint(token),salt))
    else:
        token = secrets.token_hex(16)
    count = db.execute('SELECT COUNT(*) FROM handles').fetchone()[0]
    check(count < MAX_REVIEWS)
    db.execute('INSERT INTO handles VALUES (?,?,?,?,NULL,NULL)',
               (fingerprint(token),name,min(now+LIFETIME,row['expires']),comparison))
    audit(db, now, 'prepared')
    return retrieve(db, registry, now, token, row)


def retrieve(db, registry, now, token, row=None):
    check(matches(TOKEN, token))
    handle = db.execute('SELECT * FROM handles WHERE id=?',(fingerprint(token),)).fetchone()
    check(handle is not None and handle['expires'] > now)
    return dict(version=1, review_id=token, **projection(db,registry,now,handle,row))


def projection(db, registry, now, handle, row=None):
    registry.deadline = handle['expires']
    name = handle['name']
    if row is None:
        row = db.execute('SELECT * FROM sources WHERE name=?',(name,)).fetchone()
        check(row and row['policy'] == registry.key and row['summary'] and row['expires'] > now)
        if 'file' in registry.sources[name]:
            check(registry.load(name)[1] == row['fingerprint'])
    summary = json.loads(row['summary'])
    if handle['comparison'] is not None:
        compare(summary,handle['comparison'])
    return dict(source=name, period=registry.sources[name]['period'],
                revision=row['revision'], through=row['through'], kind=registry.sources[name]['kind'],
                expires=handle['expires'], **summary)


def call(policy: Path, tool: str, arguments: dict):
    """The complete agent capability surface. No business-state writes."""
    registry = Registry(policy)
    check(isinstance(arguments,dict))
    with transaction(registry) as (db, now):
        if tool == 'list_sources':
            check(not arguments)
            sources = []
            for name, rule in registry.sources.items():
                row = db.execute('SELECT * FROM sources WHERE name=? AND policy=? AND expires>?',
                                 (name,registry.key,now)).fetchone()
                if 'file' in rule:
                    try:
                        package, signature = registry.load(name)
                        if row and row['fingerprint'] != signature and row['revision'] >= package['revision']:
                            package = None
                        row = package
                    except (KeyError,ValueError,TypeError,OSError):
                        row = None
                sources.append(describe(rule,name,row))
            return dict(version=1,sources=sources)
        if tool == 'get_spend_review':
            check(set(arguments) == {'review_id'})
            return retrieve(db,registry,now,arguments['review_id'])
        check(tool == 'prepare_spend_review' and
              set(arguments) in ({'source','period'}, {'source','period','budget'}))
        name = arguments['source']
        check(isinstance(name,str) and name in registry.sources and
              arguments['period'] == registry.sources[name]['period'])
        check('budget' not in arguments or matches(BUDGET,arguments['budget']))
        return prepare(db,registry,now,name,arguments.get('budget'))


def ingest(policy, name, raw):
    """Operator-only input, outside the model protocol."""
    registry = Registry(policy)
    with transaction(registry) as (db,now):
        return prepare(db, registry, now, name, incoming=raw)


def transfer(policy, operation, secret):
    """Rotate a private CLI code into a tab-only grant, consumed on acceptance."""
    check(matches(TOKEN,secret) and operation in ('issue','pair','accept'))
    registry = Registry(policy)
    with transaction(registry) as (db, now):
        if operation == 'issue':
            retrieve(db, registry, now, secret)
            key = fingerprint(secret)
        else:
            handle = db.execute('SELECT * FROM handles WHERE stage=? AND grant_hash=?',
                                (operation, fingerprint(secret))).fetchone()
            check(handle and handle['expires'] > now)
            key = handle['id']
            review = projection(db,registry,now,handle)
        next_stage = {'issue':'pair', 'pair':'accept', 'accept':None}[operation]
        nonce = secrets.token_hex(16)
        db.execute('UPDATE handles SET grant_hash=?,stage=? WHERE id=?',
                   (fingerprint(nonce) if next_stage else None,next_stage,key))
        audit(db, now, operation)
        if operation == 'issue':
            return nonce
        response = dict(review=review,example=False)
        if next_stage:
            response['token'] = nonce
        return response


def forget(policy, name):
    """Erase the summary and pending handles. Preserve only the anti-rollback watermark."""
    registry = Registry(policy)
    check(name in registry.sources)
    with transaction(registry) as (db, now):
        db.execute('DELETE FROM handles WHERE name=?',(name,))
        db.execute('UPDATE sources SET summary=NULL,expires=0 WHERE name=?',(name,))
        audit(db, now, 'forgotten')
