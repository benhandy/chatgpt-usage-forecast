"""Immutable, partitioned local evidence snapshots. Caller owns the private path."""
import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from .ingest import check, normalize


@contextmanager
def open_db(path):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS evidence (
            workspace TEXT, source TEXT, revision INTEGER, recorded TEXT, sha TEXT, body TEXT,
            PRIMARY KEY(workspace, source, revision))""")
        with db:
            yield db


def checksum(body):
    return hashlib.sha256(body.encode()).hexdigest()


def publish(path, data):
    view = normalize(data)
    body = json.dumps(view, sort_keys=True, separators=(',', ':'))
    partition = (view['workspace'], view['source'])
    revision = view['revision']
    digest = checksum(body)
    with open_db(path) as db:
        db.execute('BEGIN IMMEDIATE')
        prior = db.execute("""SELECT revision, recorded, sha, body FROM evidence
                              WHERE workspace=? AND source=? ORDER BY revision DESC LIMIT 1""",
                           partition).fetchone()
        if prior:
            check(checksum(prior[3]) == prior[2], 'Snapshot failed integrity check.')
            if prior[0] == revision:
                check(prior[2] == digest, 'Conflicting evidence at the same revision.')
                return view
            check(prior[0] < revision and prior[1] <= view['recorded'], 'Stale revision.')
        db.execute('INSERT INTO evidence VALUES (?,?,?,?,?,?)',
                   (*partition, revision, view['recorded'], digest, body))
    return view


def latest(path, workspace, source, revision=None):
    with open_db(path) as db:
        row = db.execute("""SELECT sha, body FROM evidence WHERE workspace=? AND source=?
                            AND (? IS NULL OR revision=?) ORDER BY revision DESC LIMIT 1""",
                         (workspace, source, revision, revision)).fetchone()
    if row is None:
        return None
    check(checksum(row[1]) == row[0], 'Snapshot failed integrity check.')
    return json.loads(row[1])
