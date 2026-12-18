"""Read approved local records. Run the demo without a model or provider key."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

from .registry import MAX_PACKAGE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command',required=True)
    commands.add_parser('demo')
    commands.add_parser('examples').add_argument('directory',type=Path)
    for cmd in ['mcp','list','prepare','get','ingest','pair','forget']:
        sub = commands.add_parser(cmd)
        sub.add_argument('--policy',type=Path,required=True)
        if cmd in ('prepare','ingest','forget'):
            sub.add_argument('--source',required=True)
        if cmd == 'prepare':
            sub.add_argument('--period',required=True)
            sub.add_argument('--budget')
    args = parser.parse_args()
    if args.command == 'mcp':
        from .transport import serve
        serve(args.policy)
        return
    if args.command in ('demo','examples'):
        from .examples import fixtures
        if args.command == 'examples':
            args.directory.mkdir(mode=0o700)
            fixtures(args.directory)
            print('Synthetic operator directory created.')
            return
        from .client import run
        with tempfile.TemporaryDirectory() as root:
            policy = fixtures(Path(root))
            for src in ('april','missing','bridge','conflict','may'):
                sources, review, repeated = run(policy,src,'2025-05' if src=='may' else '2025-04')
                print(src,review['status'],review['headline'],review['caption'],review['action'])
        return
    from .service import call, ingest, transfer, forget
    if args.command == 'forget':
        forget(args.policy,args.source)
        return
    if args.command == 'list':
        result = call(args.policy,'list_sources',{})
    elif args.command == 'prepare':
        params = dict(source=args.source,period=args.period)
        if args.budget is not None:
            params['budget'] = args.budget
        result = call(args.policy,'prepare_spend_review',params)
    elif args.command == 'ingest':
        result = ingest(args.policy,args.source,sys.stdin.buffer.read(MAX_PACKAGE+1))
    else:
        token = sys.stdin.readline(34).strip()
        if args.command == 'pair':
            print(transfer(args.policy,'issue',token))
            return
        result = call(args.policy,'get_spend_review',{'review_id':token})
    print(json.dumps(result,allow_nan=False,indent=2))


if __name__ == '__main__':
    try:
        main()
    except Exception:
        sys.exit('Review unavailable. Check local permissions, source, coverage and revision.')
