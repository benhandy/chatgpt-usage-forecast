"""Run the offline lab, compare two saved reports, or reproduce a single decision."""
import argparse
import json
from pathlib import Path
from lab.runner import SETS, run, read, POLICIES
from lab.replay import reproduce


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    for mode in SETS:
        p=sub.add_parser(mode)
        p.add_argument('--out',type=Path,default=Path('private/stress')/mode)
        p.add_argument('--reset',action='store_true',help='ignore cached seeds')
    one=sub.add_parser('case')
    one.add_argument('seed',type=int,choices=tuple(s for seq in SETS.values() for s in seq))
    one.add_argument('company',type=int,choices=range(6))
    one.add_argument('month',type=int,choices=range(1,13))
    pair=sub.add_parser('compare')
    pair.add_argument('reports',type=Path,nargs=2)
    args=parser.parse_args()
    if args.command=='case':
        print(json.dumps(reproduce(args.seed,args.company,args.month),sort_keys=True,indent=2))
    elif args.command=='compare':
        a,b=map(read,args.reports)
        left={r['seed']:r for r in a['paired']}
        common=[r for r in b['paired'] if r['seed'] in left]
        if not common:
            parser.error('No matched annual seeds.')
        print(json.dumps(dict(sameProtocol=a['hash']==b['hash'],seeds=len(common),
                              benefitDeltaCents={k:sum(r[k]-left[r['seed']][k] for r in common)
                                                 for k in POLICIES}),indent=2))
    else:
        run(args.command,args.out,args.reset)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit('Cancelled. Run again to resume completed seeds.')
    except (OSError,ValueError,KeyError,TypeError) as error:
        raise SystemExit('Lab unavailable: '+str(error))
