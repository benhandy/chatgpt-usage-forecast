"""Offline synthetic export benchmark. See protocol.md and README.md."""
import argparse
import base64
import contextlib
import csv
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import naive
import reports
import score
from hashes import digest, encode, sha, source_hash

HERE = Path(__file__).resolve().parent
PARTITIONS = ('dev', 'eval', 'final')


def read_dev():
    with (HERE / 'dev.jsonl').open() as stream:
        for line in stream:
            yield json.loads(line)


def validated(splits):
    # Development-only distribution has no generator and no other sets.
    if (HERE / 'dev.jsonl').is_file():
        if splits != ('dev',):
            raise SystemExit('Development distribution only supports --split dev')
        manifest = json.loads((HERE / 'development.json').read_text())
        for name, checksum in manifest['files'].items():
            if sha((HERE / name).read_bytes()) != checksum:
                raise SystemExit(f'Changed file: {name}')
        return manifest['partitions'], read_dev()
    import corpus
    records = corpus.verify(splits)
    return records, (item for split in splits for item in corpus.generate(split))


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path.cwd(), help='candidate source root')
    parser.add_argument('--compare', type=Path, help='optional pinned baseline source root')
    parser.add_argument('--split', choices=(*PARTITIONS, 'all'), default='dev')
    parser.add_argument('--output', type=Path, help='JSON report, include case-level outcomes')
    parser.add_argument('--export', type=Path, help='materialize documents and expected.json per case')
    parser.add_argument('--case', action='append', help='restrict to case ID, repeatable')
    parser.add_argument('--smoke', action='store_true', help='one fixed case per layout')
    parser.add_argument('--verify', action='store_true', help='check corpus only, no scoring')
    parser.add_argument('--strict', action='store_true', help='fail for candidate exceptions or safety issues')
    return parser.parse_args()


@contextlib.contextmanager
def adapter(source):
    if not (source / 'evidence' / 'ordinary.py').is_file():
        raise SystemExit('Expected --source or --compare to contain evidence/ordinary.py')
    with subprocess.Popen([sys.executable, '-I', '-B', str(HERE / 'adapter.py'), str(source.resolve())],
                          text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        def call(bundle, choices):
            packet = dict(files=bundle['files'], choices=choices)
            child.stdin.write(encode(packet).decode() + '\n')
            child.stdin.flush()
            line = child.stdout.readline()
            if not line:
                raise RuntimeError('Adapter stopped before returning a result')
            return json.loads(line)
        try:
            yield call
        finally:
            child.stdin.close()
            if child.wait(timeout=10):
                raise RuntimeError('Adapter failed')


def decoded(bundle):
    return [(name, base64.b64decode(b)) for name, b in bundle['files']]


def comparator(bundle, choices):
    try:
        return naive.review(decoded(bundle), choices)
    except (ValueError, UnicodeError, zipfile.BadZipFile, csv.Error) as exc:
        return {'adapter_exception': type(exc).__name__}


def run_one(bundle, engine):
    calls, exceptions = [], []
    def ask(choices):
        response = engine(bundle, choices)
        if response.get('adapter_exception'):
            exceptions.append(response['adapter_exception'])
        calls.append(dict(choices=choices, preview=response))
        return response
    result = score.score(bundle['fact'], ask)
    result.update(exceptions=exceptions, calls=calls)
    return result


def process(bundle, engines, export):
    fact = bundle['fact']
    case = {k: v for k, v in fact.items() if k != 'marker'}
    files = decoded(bundle)
    case.update(design=bundle['design'], format=bundle['format'], structural=bundle['structural'],
                coordinates=bundle['coordinates'], documents={k: sha(v) for k, v in files})
    if export:
        directory = export / case['id']
        directory.mkdir(parents=True, exist_ok=True)
        for name, data in files:
            (directory / name).write_bytes(data)
        (directory / 'expected.json').write_bytes(clean(case))
    return dict(case=case, **{k: run_one(bundle, call) for k, call in engines.items()})


def clean(data):
    return re.sub(rb'private-[0-9a-f]{16}', b'[redacted]', encode(data), flags=re.I) + b'\n'


def main():
    args = arguments()
    splits = PARTITIONS if args.split == 'all' else (args.split,)
    records, bundles = validated(splits)
    if args.verify and not args.export:
        print(json.dumps(records, sort_keys=True))
        return
    rows, sources = [], {}
    with contextlib.ExitStack() as stack:
        engines = {}
        if not args.verify:
            if args.compare:
                sources['baseline'] = source_hash(args.compare)
                pinned = json.loads((HERE / 'commitment.json').read_text())
                if pinned['baseline_python'] != sources['baseline']:
                    raise SystemExit('Baseline Python digest differs from commitment')
                engines['baseline'] = stack.enter_context(adapter(args.compare))
            engines['naive'] = comparator
            sources['candidate'] = source_hash(args.source)
            engines['candidate'] = stack.enter_context(adapter(args.source))
        for bundle in bundles:
            fact = bundle['fact']
            if args.case and fact['id'] not in args.case:
                continue
            if args.smoke and fact['index'] != fact['layout'] % 25:
                continue
            rows.append(process(bundle, engines, args.export))
    if not rows or (args.case and {x['case']['id'] for x in rows} != set(args.case)):
        raise SystemExit('No matching cases or unknown case ID')
    if args.verify:
        print('Verified and exported', len(rows))
        return
    for key, root in (('candidate', args.source), ('baseline', args.compare)):
        if root and sources[key] != source_hash(root):
            raise SystemExit(f'Source changed while scoring: {key}')
    card = reports.report(rows, engines)
    report = dict(version=1, partitions=records, sources=sources, count=len(rows),
                  selection=digest([x['case']['id'] for x in rows]), scorecard=card, cases=rows)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(clean(report))
    print(json.dumps(card['overall'], sort_keys=True, indent=2))
    observed = card['overall']['candidate']
    if args.strict and (observed['safety_cases'] or observed['exceptions']):
        raise SystemExit('Candidate safety issues or exceptions detected')


if __name__ == '__main__':
    main()
