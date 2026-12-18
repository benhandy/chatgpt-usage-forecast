"""Only a local operator can select sources. A tool request supplies an alias."""
import hashlib
import os
from pathlib import Path
import re
import stat
from datetime import date

from evidence.ingest import check, code, loads

MAX_PACKAGE = 22_000_000
MAX_CONFIG = 64_000
TOKEN = re.compile(r'[0-9a-f]{32}')
ALIAS = re.compile(r'[a-z][a-z0-9-]{0,31}')
PERIOD = re.compile(r'[0-9]{4}-(?:0[1-9]|1[0-2])')
BUDGET = re.compile(r'(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,2})?')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def matches(pattern, value):
    return isinstance(value, str) and bool(pattern.fullmatch(value))


def private_read(path, size):
    # These files and the dedicated parent directory belong to the launching
    # operator. Do not follow replacement symlinks or wait on special files.
    check(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'))
    info = path.parent.stat()
    check(info.st_uid == os.getuid() and not info.st_mode & 0o077)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as data:
        info = os.fstat(fd)
        check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and
              info.st_uid == os.getuid() and not info.st_mode & 0o077)
        check(0 < info.st_size <= size)
        raw = data.read(size + 1)
        check(len(raw) == info.st_size and info.st_mtime_ns == os.fstat(fd).st_mtime_ns)
        return raw


class Registry:
    """The policy's byte commitment binds all snapshots, receipts and grants."""
    def __init__(self, policy):
        self.path = Path(policy).absolute()
        raw = private_read(self.path, MAX_CONFIG)
        self.key = digest(raw)
        self.pending = {}
        self.deadline = None
        data = loads(raw)
        check(isinstance(data, dict) and set(data) == {'version', 'organization', 'sources'})
        check(type(data['version']) is int and data['version'] == 1)
        check(matches(ALIAS, data['organization']))
        self.sources = data['sources']
        check(isinstance(self.sources, dict) and 1 <= len(self.sources) <= 32)
        files = set()
        for name, rule in self.sources.items():
            check(matches(ALIAS, name) and isinstance(rule, dict))
            code(name)
            fields = {'kind', 'period', 'metrics', 'workspaces', 'complete_pool'}
            check(fields <= rule.keys() <= fields | {'file', 'crosswalk'})
            check(matches(PERIOD, rule['period']))
            check(rule['kind'] in ('bill', 'spend', 'credits'))
            check(rule['metrics'] in ('full', 'usage') and type(rule['complete_pool']) is bool)
            scopes = rule['workspaces']
            check(isinstance(scopes, list) and 1 <= len(scopes) <= 32 and
                  all(matches(ALIAS, s) for s in scopes) and len(set(scopes)) == len(scopes))
            if rule['kind'] != 'credits':
                check(rule['metrics'] == 'full' and len(scopes) == 1 and not rule['complete_pool'])
            if 'file' in rule:
                filename = rule['file']
                check(isinstance(filename, str) and re.fullmatch(r'[a-z0-9_-]{1,50}\.json', filename))
                check(filename not in files and filename != self.path.name)
                files.add(filename)
            if 'crosswalk' in rule:
                check(rule['kind'] == 'bill' and isinstance(rule['crosswalk'], list) and 1 <= len(rule['crosswalk']) <= 64)

    def load(self, name, incoming=None):
        rule = self.sources[name]
        check(('file' in rule) == (incoming is None))
        raw = private_read(self.path.with_name(rule['file']), MAX_PACKAGE) if incoming is None else incoming
        check(isinstance(raw, bytes) and 0 < len(raw) <= MAX_PACKAGE)
        doc = loads(raw)
        check(isinstance(doc, dict) and set(doc) == {
            'version', 'source', 'period', 'kind', 'revision', 'through', 'payload'})
        check(doc['source'] == name and doc['period'] == rule['period'] and
              doc['kind'] == rule['kind'] and isinstance(doc['payload'], dict))
        check(type(doc['version']) is int and doc['version'] == 1 and
              type(doc['revision']) is int and 1 <= doc['revision'] <= 2**53 - 1)
        day = date.fromisoformat(doc['through'])
        check(day.isoformat() == doc['through'] and doc['through'][:7] == rule['period'])
        signature = digest(raw)
        if incoming is None:
            self.pending[name] = signature
        return doc, signature

    def verify_reads(self):
        """Last possible check of local input files before committing a review."""
        for name, expected in self.pending.items():
            path = self.path.with_name(self.sources[name]['file'])
            check(digest(private_read(path, MAX_PACKAGE)) == expected)
        check(digest(private_read(self.path, MAX_CONFIG)) == self.key)
