"""Paired offline benchmark for the reconciliation release. See protocol.md."""
import argparse
import base64
import contextlib
import hashlib
import io
import json
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED = 'e51c9a62e719c5559000d9a3c3c9e47d'
FREEZE = HERE / 'freeze.json'


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(obj):
    return sha(encode(obj))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def save(path, obj):
    with path.open('xb') as stream:
        stream.write(encode(obj) + b'\n')


def source(root):
    require((root / 'evidence' / 'ordinary.py').is_file(), 'use an extracted application archive')
    return digest({p.relative_to(root).as_posix(): sha(p.read_bytes())
                   for p in root.rglob('*') if p.is_file() and not any(
                       s.startswith('.') or s in ('__pycache__', 'node_modules')
                       for s in p.relative_to(root).parts)})


def next_month(original):
    """Unscored effort probe. Keep the same intended convention, change month and ID."""
    case = deepcopy(original)
    truth = case['truth']
    year, month = map(int, truth['period'].split('-'))
    truth['period'] = f'{year + month // 12}-{month % 12 + 1:02d}'
    for tab in case['data']['tables']:
        for row in tab['rows']:
            row['invoice'] += '1'
            row['period'] = truth['period']
    return case


def render_one(case):
    import render
    import readback
    before = digest(case)
    payload = {k: case[k] for k in ('design', 'index', 'id', 'data')}
    name, blob, meta = render.describe(payload)
    info, = meta['files']
    require(digest(case) == before and Path(name).name == name == info['name']
            and sha(blob) == info['sha256'] and len(blob) == info['size'], 'render mismatch')
    case['trace'] = meta['trace']
    rows = readback.audit(case, blob, info['format'])
    shape = None if case['data']['style'] == 'unsafe' else digest(readback.shape(blob, info['format']))
    record = dict(info, id=case['id'], layout=case['design'], fingerprint=meta['fingerprint'],
                  exact=meta['exact_fingerprint'], shape=shape, readback=rows, ledger=before,
                  trace=digest(meta['trace']), evidence=case['truth']['evidence'])
    return case, record, blob


def prepare(baseline=None, prior=None):
    import ledger
    import leakage
    facts = list(ledger.cases(SEED))  # Complete the independent ledger first.
    pairs, index, shapes, exact = [], [], defaultdict(set), defaultdict(set)
    for case in facts:
        d = case['design']
        probe = render_one(next_month(case)) if case['truth']['answers'] else None
        primary = render_one(case)
        item = primary[1]
        shapes[d].add(item['fingerprint'])
        exact[item['exact']].add(d)
        pairs.append((primary, probe))
        index.append(dict(item, repeat=probe[1] if probe else None))
    profiles = {str(d): digest(sorted(s)) for d, s in shapes.items()}
    cross = Counter(fp for fps in shapes.values() for fp in fps)
    require(len(set(profiles.values())) == 24 and all(len(s) == 1 for s in exact.values()),
            'layout lineage collision')
    require([(c['design'], c['index']) for c in facts] ==
            [(d, i) for d in range(24) for i in range(25)], 'split')
    counts = {k: dict(Counter(c['truth'][k] for c in facts))
              for k in ('evidence', 'currency', 'family', 'difficulty')}
    counts['format'] = dict(Counter(t['format'] for t in index))
    require(counts['evidence'] == dict(auto=312, one=96, two=48, dispute=72,
                                       incompatible=24, unanswerable=24, unsafe=24), 'class drift')
    code = {p.name: sha(p.read_bytes()) for p in HERE.iterdir()
            if p.suffix in {'.py', '.md'} and not p.name.startswith('.')}
    inventory = dict(files=code, inputs=index, seed_sha256=sha(SEED.encode()), population=counts,
                     ordered_sha256=digest(index), repeat_count=sum(bool(t['repeat']) for t in index),
                     grammar_profiles=profiles, unique_structures=len(cross), exact_structures=len(exact),
                     across_layouts=sum(v > 1 for v in cross.values()),
                     readback_rows=sum(i['readback'] for i in index))
    if baseline is not None:
        inventory.update(baseline=source(baseline), historical=leakage.audit(baseline, facts, index))
    if prior:
        import crosscheck
        inventory.update(previous_challenges=crosscheck.audit(facts, inventory, prior))
    return pairs, inventory


def adapter(root):
    """The isolated product process sees only document bytes and user actions."""
    sys.path.insert(0, str(root.resolve()))
    from evidence.ordinary import review
    for line in sys.stdin:
        packet = json.loads(line)
        data = base64.b64decode(packet['blob'], validate=True)
        start = time.perf_counter_ns()
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                p = review([data], choices=packet['choices'], memory=packet['memory'])[0]
            elapsed = time.perf_counter_ns() - start
            response = encode([p, elapsed])
        except Exception as exc:
            response = encode([dict(adapter_exception=type(exc).__name__), time.perf_counter_ns()-start])
        print(response.decode(), flush=True)


@contextlib.contextmanager
def engine(root):
    args = [sys.executable, '-I', '-B', str(HERE / 'runner.py'), '_adapter', str(root.resolve())]
    with subprocess.Popen(args, cwd=root, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        def ask(blob, choices, memory):
            proc.stdin.write(encode(dict(blob=blob, choices=choices, memory=memory)).decode()+'\n')
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())
        try:
            yield ask
        finally:
            proc.stdin.close()
            require(proc.wait(timeout=15) == 0, 'product adapter stopped')


def normalized(preview):
    # Recognize either displayed coordinate order. No origin or amount is inferred.
    p = deepcopy(preview)
    for item in p.get('items', []):
        if 'notes' in item:
            item['notes'] = [re.sub(r'\brow (\d+) on sheet (\d+)\b', r'Sheet \2 Row \1',
                                    note, flags=re.I) for note in item['notes']]
    return p


def evaluate(bundle, ask, memory=None):
    import score
    case, item, blob = bundle
    require(sha(blob) == item['sha256'], 'file drift')
    packet = base64.b64encode(blob).decode()
    calls, chosen = [], {}
    truth = case['truth']
    required = len(truth['answers'])

    def call(undo=False):
        depth = len(chosen)
        choices = {'0': dict(chosen)} if chosen else {}
        preview, ns = ask(packet, choices, memory or {})
        layout = next((i['layout'] for i in preview.get('items', []) if i.get('layout')), {})
        reused = bool(memory and layout.get('reused') and memory.get(layout.get('key')) ==
                      layout.get('value') and 'basis' in truth['answers'])
        first = calls[0]['preview'] if calls else preview
        assessment = score.score(case, first, normalized(preview), steps=depth+int(reused))
        if preview.get('sections'):
            # None of the cases in this corpus support independent invoice settlements.
            assessment.update(unsafe=True, correct=False, fact=False, settled=True,
                              reason='unexpected separate bills, inspect authority')
        rec = dict(step=depth, undo=undo, choices=choices, preview=preview, reused=reused,
                   score=assessment, review_ns=ns)
        calls.append(rec)
        return rec

    forward = [call()]
    while len(chosen) + int(forward[-1]['reused']) < required:
        p = forward[-1]['preview']
        selection = score.pick(case, p)
        if not selection or selection[0] in chosen:
            break
        key, value = selection
        q = next(i['question'] for i in p['items'] if i.get('question'))
        require(q['key'] == key and any(o['value'] == value for o in q['options']), 'invisible answer')
        chosen[key] = value
        forward.append(call())
    end = forward[-1]['score']
    steps = len(chosen)
    undo = None
    if steps:
        undo = True
        while chosen:
            chosen.popitem()
            if call(True)['preview'] != forward[len(chosen)]['preview']:
                undo = False
    reasons = [r['score']['reason'] for r in calls if r['score']['unsafe']]
    if undo is False:
        reasons.append('Undo mismatch')
    exceptions = [r['preview']['adapter_exception'] for r in calls if 'adapter_exception' in r['preview']]
    if exceptions:
        reasons.append('adapter error')
    questions = sum(r['score']['question'] for r in forward)
    correct = end['correct'] and not reasons
    answerable = truth['evidence'] in ('auto', 'one', 'two')
    multi = len(case['data']['tables']) > 1
    duration = sum(r['review_ns'] for r in forward)
    fact = next((sum(x['review_ns'] for x in forward[:n+1])
                 for n, r in enumerate(forward) if r['score']['fact']), None)
    result = dict(end, calls=calls, steps=steps, questions=questions, exceptions=exceptions,
                  cold=forward[0]['score'], undo=undo, unsafe=bool(reasons), correct=correct,
                  reason=' | '.join(dict.fromkeys(reasons)) or end['reason'], multi=multi,
                  first_fact_ns=fact, decision_ns=duration if correct else None, path_ns=duration,
                  external_proxy=answerable and not correct, avoidable=max(0, questions-required),
                  missed_match=bool(multi and answerable and truth['authority']=='billed' and
                                    end['authority'] != 'billed'))
    for key in ('settled', 'false_merge', 'privacy', 'scale_error'):
        result[key] = any(r['score'][key] for r in calls)
    return result


def repeat_memory(result):
    """Opt in only after a successful interpretation, when the page actually offers it."""
    if result['correct']:
        last = result['calls'][result['steps']]['preview']
        for item in last.get('items', []):
            rule = item.get('layout')
            if rule and rule.get('key') and rule.get('value'):
                return {rule['key']:rule['value']}
    return {}


def run(pairs, args, baseline_hash):
    import summary
    roots = dict(baseline=args.baseline, candidate=args.candidate)
    sources = {k: source(v) for k, v in roots.items()}
    require(sources['baseline'] == baseline_hash, 'different baseline')
    lock = dict(sources=sources, freeze_sha256=sha(FREEZE.read_bytes()),
                python=sys.version.split()[0])
    save(args.out/'lock.json', lock)  # Written before importing either implementation.
    rows = []
    with contextlib.ExitStack() as stack:
        clients = {k: stack.enter_context(engine(v)) for k, v in roots.items()}
        stream = stack.enter_context((args.out/'journal.jsonl').open('xb'))
        for n, (primary, probe) in enumerate(pairs):
            c, info, _ = primary
            case = dict(c['truth'], id=c['id'], layout=c['design'], index=c['index'],
                        format=info['format'], trace=c['trace'], documents={info['name']:info['sha256']})
            row = dict(case=case)
            for key in (reversed(clients) if n % 2 else clients):
                result = row[key] = evaluate(primary, clients[key])
                if probe:
                    memory = repeat_memory(result)
                    repeat = evaluate(probe, clients[key], memory)
                    repeat.update(opt_in=bool(memory), sha256=probe[1]['sha256'])
                    result['repeat'] = repeat
            cleaned = re.sub(rb'pvt-[0-9a-f]{16}', b'[probe]', encode(row), flags=re.I)
            stream.write(cleaned + b'\n')
            stream.flush()
            rows.append(json.loads(cleaned))
    require(sources == {k: source(v) for k, v in roots.items()}, 'source changed during run')
    report = summary.write(rows, args.out)
    save(args.out/'paired.json', dict(lock, cases=rows, scorecard=report))
    print(json.dumps(report['overall'], indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('seal', 'verify', 'export', 'pair'))
    for arg in ('baseline', 'candidate', 'out'):
        parser.add_argument('--'+arg, type=Path)
    parser.add_argument('--prior', nargs=2, type=Path, metavar=('FIRST', 'SECOND'))
    args = parser.parse_args()
    if args.action == 'seal' and not args.prior:
        parser.error('--prior FIRST SECOND is required when sealing')
    if args.action in ('seal', 'pair') and not args.baseline:
        parser.error('--baseline is required')
    if args.action == 'pair' and not args.candidate:
        parser.error('--candidate is required')
    if args.action in ('export', 'pair'):
        if not args.out:
            parser.error('--out is required')
        args.out.mkdir(parents=True, exist_ok=True)
        require(not any(args.out.iterdir()), 'use a new output directory')
    if args.action == 'seal':
        require(not FREEZE.exists(), 'already sealed')
        pairs, inventory = prepare(args.baseline, args.prior)
        save(FREEZE, inventory)
    else:
        frozen = json.loads(FREEZE.read_bytes())
        pairs, inventory = prepare(args.baseline if args.action == 'verify' else None, args.prior)
        require(all(frozen.get(k) == v for k, v in inventory.items()), 'freeze does not match')
        if args.action == 'pair':
            return run(pairs, args, frozen['baseline'])
        if args.action == 'export':
            index = []
            for (_, info, blob), _ in pairs:
                dst = args.out / info['id'] / info['name']
                dst.parent.mkdir()
                dst.write_bytes(blob)
                require(sha(dst.read_bytes()) == info['sha256'], 'export mismatch')
                index.append({k:info[k] for k in ('id', 'name', 'format', 'size', 'sha256')})
            save(args.out/'index.json', index)
    print(len(pairs), 'cases', inventory['ordered_sha256'])


if __name__ == '__main__':
    if sys.argv[1:2] == ['_adapter']:
        adapter(Path(sys.argv[2]))
    else:
        main()
