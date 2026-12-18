"""Trusted upstream process. Stream a complete package without using the agent protocol."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('file', type=Path)
    p.add_argument('--kind',choices=['credits','bill','spend'],required=True)
    p.add_argument('--workspace', help='Approved billing alias for a single-workspace bill')
    p.add_argument('--source',required=True)
    p.add_argument('--through',required=True,help='Last included date in YYYY-MM-DD form')
    p.add_argument('--revision',type=int,required=True)
    args = p.parse_args()
    with args.file.open('rb') as stream:
        body = stream.read(16_000_001)
    if not 0 < len(body) <= 16_000_000:
        p.error('Expected one complete package payload up to 16 MB.')
    if (args.kind == 'bill') != bool(args.workspace):
        p.error('Supply --workspace for bills only.')
    if args.kind == 'bill':
        body = json.dumps(dict(file=base64.b64encode(body).decode('ascii'),
                               sha256=hashlib.sha256(body).hexdigest(),workspace=args.workspace)).encode()
    # Preserve every input digit and duplicate key for the independent receiver.
    # Validate the outer payload is one JSON object before framing it.
    if not isinstance(json.loads(body,parse_float=str),dict):
        p.error('Expected one JSON object.')
    meta = dict(version=1,source=args.source,through=args.through,period=args.through[:7],
                revision=args.revision,kind=args.kind)
    sys.stdout.buffer.write(json.dumps(meta).encode()[:-1]+b',"payload":'+body+b'}\n')


if __name__ == '__main__':
    try:
        main()
    except (OSError,ValueError,RecursionError):
        sys.exit('Cannot read the approved input. Check its size and export format.')
