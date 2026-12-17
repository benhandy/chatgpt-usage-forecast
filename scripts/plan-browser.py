"""Run from a yawn.spend checkout with Playwright and Chromium installed.

Run NODE_PATH="$PWD/node_modules" python3 scripts/plan-browser.py > timings.json
Use --legacy for the previous 2723540 build without portfolio controls.
No personal data is read. Requests and state are confined to loopback and temp files.
"""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import hashlib
import json
import math
import os
import platform
import resource
from shutil import which
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))


def metrics(xs):
    return dict(n=len(xs), median=round(median(xs), 3),
                p95=sorted(xs)[math.ceil(len(xs)*0.95)-1], samples=xs)


def synthetic(path, n, priced):
    from scripts.benchmark import generate
    generate(path, n, priced)
    d = json.loads(path.read_text())
    # Create a new synthetic benchmark window ending today. No operator records.
    end = datetime.now(timezone.utc).date()
    ev = d['evidence']
    offset = end - date.fromisoformat(ev['end'])
    for row in [ev,*ev['rows']]:
        for k in ['start','end']:
            if k in row:
                row[k] = (date.fromisoformat(row[k]) + offset).isoformat()
    ev['recorded'] = str(end) + 'T00:00:00Z'
    for contract in d['terms'].values():
        contract['evaluation']['tested'] = (end - timedelta(days=3)).isoformat()
    path.write_text(json.dumps(d,separators=(',',':')))
    return ev['end']


def serve(tmp, legacy):
    import dashboard
    from opportunities import service
    os.chdir(tmp)
    q = service.query
    solver_ms = []
    if not legacy:
        from opportunities import decision
        original = decision.solve
        def timed_solve(*a,**kw):
            start = perf_counter_ns()
            result = original(*a, **kw)
            solver_ms.append(round((perf_counter_ns() - start)/1e6,3))
            return result
        decision.solve = timed_solve

    request_count = 0
    def timed_query(path, request, *args):
        nonlocal request_count
        request_count += 1
        solver_ms.clear()
        start = perf_counter_ns()
        result = q(path, request, *args)
        elapsed = round((perf_counter_ns()-start)/1e6,3)
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        with open("service.jsonl","a") as out:
            print(json.dumps(dict(op=request['op'], ms=elapsed, solve=solver_ms,
                                  peakRssMiB=round(rss/(2**20 if sys.platform=='darwin' else 1024),2))),file=out)
        return result
    service.query = timed_query
    # Use the real handler's encoder, without a second serialization.
    real_json = dashboard.json
    class MeasuredJson:
        def __getattr__(self,name):
            return getattr(real_json,name)
        def dumps(self,*a,**kw):
            start=perf_counter_ns()
            raw=real_json.dumps(*a,**kw)
            elapsed=round((perf_counter_ns()-start)/1e6,3)
            with open('encoding.jsonl','a') as out:
                print(json.dumps(dict(request=request_count,ms=elapsed)),file=out)
            return raw
    dashboard.json = MeasuredJson()
    sys.argv = ['dashboard.py','--demo','--port','0','--opportunities','sample.json']
    sys.exit(dashboard.main())


def run_case(n, priced, legacy):
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp)/'sample.json'
        end = synthetic(source,n,priced)
        p = subprocess.Popen([sys.executable,__file__,'--serve',tmp,str(int(legacy))],
                             stdout=subprocess.PIPE, text=True)
        try:
            base = p.stdout.readline().split()[1].removesuffix('/inbox').rstrip('/')
            assert base.startswith('http://127.0.0.1:')
            cmd = ['node',str(HERE/'plan-browser.cjs'),base,str(priced),str(int(legacy))]
            result = json.loads(subprocess.check_output(cmd,timeout=240))
        finally:
            p.terminate()
            p.wait(timeout=10)
        service = [json.loads(line) for line in (Path(tmp)/'service.jsonl').read_text().splitlines()]

        encoded = [json.loads(line) for line in (Path(tmp)/'encoding.jsonl').read_text().splitlines()]
        timing = {r['request']:r['ms'] for r in encoded}
        assert len(timing) == len(encoded)
        encodings = [timing.get(i+1,0.0) for i in range(len(service))]
        result['serializationMs'] = {op:metrics([ms for r,ms in zip(service,encodings) if r['op']==op])
                                     for op in sorted({r['op'] for r in service})}
        result.update(rows=n,priced=priced,windowEndExclusive=end,inputBytes=source.stat().st_size,
                      servicePeakMiB=max(r['peakRssMiB'] for r in service))
        result['serviceMs'] = {op:metrics([r['ms'] for r in service if r['op']==op])
                               for op in sorted({r['op'] for r in service})}
        solve = [t for r in service for t in r['solve']]
        if solve:
            result['solverMs'] = metrics(solve)
        for k,v in result['steps'].items():
            result['steps'][k] = {key:metrics([o[key] for o in v]) for key in v[0]}
        print(n, priced, {k:v['totalMs']['median'] for k,v in result['steps'].items()},file=sys.stderr)
        return result


def main():
    legacy = '--legacy' in sys.argv
    rows = [(1000,25),(25000,100),(25000,0)]
    if '--smoke' in sys.argv:
        rows=rows[:1]
    def git(*args):
        if not (ROOT / ".git").exists() or not which("git"):
            return None
        result = subprocess.run(["git", *args], capture_output=True, text=True)
        return result.stdout.strip() if result.returncode == 0 else None
    revision = git("rev-parse", "HEAD")
    files = [Path('dashboard.py'), *Path('web/inbox').glob('*'), *Path('opportunities').glob('*.py')]
    dirty = git("status", "--porcelain", "--untracked-files=no")
    report = dict(workingTreeChanged=bool(dirty) if dirty is not None else None, revision=revision, legacy=legacy,
                  hashes={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(files) if f.is_file()},
                  host=dict(os=platform.system(), release=platform.release(), arch=platform.machine(),
                            python=platform.python_version(), cpus=os.cpu_count()),
                  protocol='One cold navigation per size in an isolated browser + server process and temp state, '
                  'then five warm navigations, goal edits, previews and filters where supported. '
                  'Initial useful render ends at a visible actionable control or completed no-offer state. '
                  'We wait for two animation frames after the completion signal. Browser timings include '
                  'automation and scheduling. Resource duration includes Python service, serialization and '
                  'loopback streaming. Body bytes are summed for JSON responses only. '
                  'downloadMs spans responseStart to responseEnd. Last-response-to-paint measures '
                  'from final responseEnd through the completion signal plus two animation frames, '
                  'or zero if no new request. Serialization covers Python JSON encoding, excluding UTF-8, zero on cached responses. '
                  'Service timing measures query execution including parsing and optional solve, before JSON '
                  'encoding. Peak RSS uses process high-water mark and JS heap is a browser sample. '
                  'p95 is nearest rank. Small synthetic samples, no live providers or shared workloads. '
                  'Legacy single-workflow preview and current portfolio preview are different tasks.',
                  cases=[run_case(n,p,legacy) for n,p in rows])
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    if '--serve' in sys.argv:
        serve(sys.argv[2],bool(int(sys.argv[3])))
    else:
        main()
