"""Run the preregistered paired downside evaluation without credentials or network."""
import argparse
import json
from pathlib import Path
from time import perf_counter

from lab.contracts import COMPANIES
from lab.protocol import HELD_OUT, canonical
from lab.runner import atomic
from risk import load_summary
from risk.report import EXPECTED, SEEDS, case, original, registration, summary
from risk.study import company_year


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('private/risk'))
    parser.add_argument('--case', nargs=3, type=int, metavar=('SEED','COMPANY','MONTH'))
    parser.add_argument('--verify', action='store_true', help='compare to the published summary')
    args = parser.parse_args()
    if args.case:
        seed, company, month = args.case
        if seed not in (*SEEDS, *HELD_OUT) or not 0 <= company < 6 or not 1 <= month <= 12:
            parser.error('Use an evaluation seed, company 0–5 and calendar month 1–12')
        print(json.dumps(case(seed, company, month), sort_keys=True, indent=2))
        return
    start = perf_counter()
    previous = original()
    if previous != EXPECTED:
        raise SystemExit(f'Original diagnostic mismatch: {previous}. Fresh run cancelled.')
    print('Replicated historical diagnostic', previous, flush=True)
    rows = []
    for seed in SEEDS:
        for i in range(len(COMPANIES)):
            rows.extend(company_year(seed, i))
        print('Paired seed', seed, flush=True)
    result = summary(rows, previous)
    if args.verify and result != load_summary():
        raise SystemExit('Evaluation changed. Review differences before updating any results.')
    for name, data in [('protocol',registration()),('rows',rows),('summary',result)]:
        atomic(args.out / (name+'.json'), canonical(data))
    print(json.dumps(result['gates'], indent=2))
    print(f'{len(rows)} synthetic company-months in {perf_counter()-start:.3f}s')


if __name__ == '__main__':
    main()
