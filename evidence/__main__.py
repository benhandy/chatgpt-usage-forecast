"""Validate one operator file. Persist or export only on explicit request."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys

from .examples import template
from .ingest import check, loads, normalize
from .providers import convert
from .store import publish


def main():
    args = argparse.ArgumentParser(description=__doc__)
    either = args.add_mutually_exclusive_group(required=True)
    either.add_argument('file', nargs='?', type=Path)
    either.add_argument('--template', choices=['workflow', 'openai', 'claude'])
    args.add_argument('--database', type=Path, help='Append normalized snapshot to a private SQLite file')
    args.add_argument('--export', type=Path, help='Write spend-1 import including pseudonyms to a NEW file')
    opts = args.parse_args()
    if opts.template:
        if opts.database or opts.export:
            args.error('Use --template alone and redirect its output.')
        print(json.dumps(template(opts.template), indent=2))
        return
    with opts.file.open('rb') as src:
        content = src.read(16*1024*1024+1)
    check(len(content) <= 16*1024*1024, 'Maximum file size is 16 MiB.')
    data = loads(content)
    if isinstance(data, dict) and 'usage' in data:
        data = convert(data)
    result = normalize(data)
    if opts.export:
        fd = os.open(opts.export, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            json.dump(data, output, indent=2)
    if opts.database:
        publish(opts.database, data)
    print(json.dumps(dict(rows=len(result['rows']), revision=result['revision'],
                          currency=result['currency'], totals=result['totals'],
                          coverage=result['coverage']), indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, sqlite3.Error):
        sys.exit('Could not read or write. Check permissions, existing files and database locks.')
    except ValueError as exc:
        print('Rejected:', exc, file=sys.stderr)
        sys.exit(2)
