"""Local benchmark for Python on macOS or Linux, using only synthetic data.

From the extracted project root or a checkout, run:
    PYTHONPATH="$PWD" python3 /path/to/benchmark.py > measurements.json

No account or external services required. Synthetic files and databases are
created in a temporary directory and removed at the end of each batch.
"""
import gc
import json
import math
import os
import platform
import resource
import statistics
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns


def measured(fn):
    start = perf_counter_ns()
    result = fn()
    return result, round((perf_counter_ns()-start)/1e6, 3)


def stats(samples):
    return {'n':len(samples), 'medianMs':statistics.median(samples),
            'p95Ms':sorted(samples)[math.ceil(.95*len(samples))-1],
            'samplesMs':samples}


def generate(path, n, priced):
    from evidence.follow import synthetic_validation
    from opportunities.fixtures import demo
    source = demo()
    data = source['evidence']
    first = date.fromisoformat(data['start'])
    rows = []
    contracts = {}
    total_cents = 0
    for i in range(n):
        key = 'item-' + str(i)
        if i < priced:
            sample = data['rows'][i % 5]
            rows.append(dict(sample, id=key, account='scope-'+str(i), project='tracked-'+str(i)))
            contracts[key] = source['terms'][sample['id']]
            if i == 0:
                # Only the workflow previewed by this benchmark needs new validation.
                terms = contracts[key]
                contracts[key] = dict(terms, evaluation=synthetic_validation(terms['evaluation'], key))
            total_cents += int(sample['amount'])*100
            continue
        # Many daily rows sharing accounts and projects. Intentionally no workflow inference.
        actor = i%433
        day = first + timedelta(days=i%30)
        amount = 1 + (i*941)%1500
        calls = 2 + (i*461)%599
        rows.append(dict(id=key, account='shared-'+str(i%11), project='proj-'+str(i%151),
            start=day.isoformat(), end=(day+timedelta(days=1)).isoformat(),
            provider='OpenAI' if i%2 else 'Anthropic',
            product='API' if i%2 else 'Claude Console', model='version-'+str(i%4),
            team='dept-'+str(actor%30), actor='p-'+str(actor), actor_type='person',
            unit='tokens', units=1300*calls, cached=200*calls, uncached=900*calls,
            requests=calls, amount=f'{amount//100}.{amount%100:02}'))
        total_cents += amount
    data.update(rows=rows, statement=f'{total_cents//100}.{total_cents%100:02}')
    source.update(terms=contracts, budget=total_cents*9500)
    path.write_text(json.dumps(source,separators=(',',':')))
    return total_cents


def worker(path, expected, n, mode):
    from opportunities import service
    # Only pin the local evidence clock. Gateway expiration still uses its own clock.
    service.utc = lambda: datetime(2025,7,1,12,tzinfo=timezone.utc)
    start = process_time_ns()
    db = path.parent/('uncached.db' if mode=='uncached' else 'cached.db')
    def query(op):
        if mode=="uncached":
            service.snapshot.cache_clear()
        request = dict(op=op)
        if op in ('state','preview'):
            request['id'] = 'item-0'
        return service.query(db, request, path)
    view, initial = measured(lambda: query('list'))
    assert len(view['rows']) == n and view['amount'] == expected*10000
    assert all('actor' not in row for row in view['rows'])
    assert view['benefit'] > 0
    assert view['totals']['statement_delta']=='0'
    length = len(json.dumps(view,separators=(',',':')).encode())
    del view
    gc.collect()
    warm = {}
    for k, runs in [('list',7),('state',5),('preview',5)]:
        samples = []
        for _ in range(runs):
            value,t = measured(lambda: query(k))
            samples.append(t)
            if k == 'preview':
                assert value['spec']['calls']==10000
            del value
        warm[k] = stats(samples)
    def full():
        return len(json.dumps(query('list'),separators=(',',':')).encode())
    warm['reloadListSerialize'] = stats([measured(full)[1] for _ in range(3)])
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(inputBytes=path.stat().st_size, firstValidatedImportMs=initial, outputBytes=length, warm=warm,
                cpuSeconds=round((process_time_ns()-start)/1e9,3),
                peakResidentMiB=round(rss/(2**20 if sys.platform=='darwin' else 1024),1))


def benchmark():
    import opportunities
    import hashlib
    cwd = Path(opportunities.__file__).parent.parent
    revision = None
    if (cwd/'.git').exists():
        try:
            revision = subprocess.check_output(
                ['git','rev-parse','HEAD'],cwd=cwd,text=True,stderr=subprocess.DEVNULL).strip()
        except (OSError, subprocess.CalledProcessError):
            pass  # Source hashes still identify an archive or non-Git local copy.
    result = dict(serviceRevision=revision,
        sources={str(p.relative_to(cwd)):hashlib.sha256(p.read_bytes()).hexdigest()
                 for pkg in ('opportunities','shadow','evidence')
                 for p in sorted((cwd/pkg).glob('*.py'))},
        machine=dict(os=platform.system(),release=platform.release(),arch=platform.machine(),
                     logicalCPUs=os.cpu_count(),python=platform.python_version()),
        method='Fresh processes per case and cache condition. Fixed evidence clock July 1, 2025 UTC. June synthetic accounts. '
               'Strict review with 600 new fictional validation pairs on item-0. '
               'File-backed service query re-reads the file each time. Uncached clears the snapshot cache before each query. Reload also serializes the response. '
               'No prior rule activity. Includes SQLite previews, excludes Python startup, HTTP, DOM, provider traffic and live concurrency. '
               'OS file cache not flushed. RSS high-water mark includes interpreter. P95 is nearest rank, small samples.',
        limit='Only local synthetic metadata measured. No live APIs or shared deployments tested.',
        datasets={})
    for label,n,priced in [('medium',1000,25), ('large',25000,100)]:
        with TemporaryDirectory() as folder:
            path = Path(folder)/'sample.json'
            amount = generate(path,n,priced)
            args = [sys.executable, __file__, str(path), str(amount), str(n)]
            measured_case = json.loads(subprocess.check_output(args+['cached'],text=True))
            uncached = json.loads(subprocess.check_output(args+['uncached'],text=True))
            assert measured_case['outputBytes'] == uncached['outputBytes']
            result['datasets'][label] = dict(rows=n,attestedIndependentAccounts=priced,
                pairsOnFirstAccount=600,pairsOnRemainingAttestations=100,statementCents=amount,uncached=uncached,**measured_case)
    return result


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without optimization to preserve assertions.')
    if len(sys.argv)==5:
        print(json.dumps(worker(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]),sys.argv[4])))
    else:
        print(json.dumps(benchmark(),indent=2))
