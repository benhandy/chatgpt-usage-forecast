"""Canonical seed artifacts. Incomplete batches resume at the last atomic seed file."""
import csv
import io
import json
import os
import platform
import subprocess
import tempfile
from pathlib import Path
from time import perf_counter

from .experiment import year
from .scoring import summary
from .policy import POLICIES
from .protocol import protocol, canonical, digest, DEMO, DEVELOPMENT, HELD_OUT
from .contracts import COMPANIES

SETS = {'quick':(DEMO,), 'dev':DEVELOPMENT, 'full':HELD_OUT}


def atomic(path,data):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as file:
        file.write(data)
    os.replace(file.name,path)


def read(path):
    data=json.loads(path.read_bytes())
    if not isinstance(data,dict) or digest(data.get('body'))!=data.get('sha256'):
        raise ValueError('Invalid or corrupt report')
    return data['body']


def save(path,body):
    atomic(path,canonical(dict(body=body,sha256=digest(body))))


def annual(seed,folder,reset=False):
    fingerprint=digest([seed,protocol()])
    file=folder/(fingerprint+'.json')
    if not reset and file.exists():
        try:
            cached=read(file)
            if cached['fingerprint']==fingerprint and len(cached['rows'])==72:
                return cached['rows']
        except (ValueError,KeyError,TypeError):
            pass
    rows=year(seed)
    save(file,dict(rows=rows,fingerprint=fingerprint))
    return rows


def spreadsheet(rows):
    out=io.StringIO()
    writer=csv.writer(out)
    writer.writerow(['seed','company','month','policy','all_in_cents','fee_cents','bill_cents',
                     'exposure_cents','outcomes','lost','quality_floor_observed_pct','units','action','cutoff'])
    for r in rows:
        for name in ('None',*POLICIES):
            p=r['paths'][name]
            writer.writerow([r['seed'],COMPANIES[r['company']],r['month'],name,p['cost'],p['fee'],
                             p['billed'],p['exposure'],p['outcomes'],p['lost'],p['quality'],p['units'],
                             p.get('key','hold'),p.get('day')])
    return out.getvalue().encode()


def run(mode,folder,reset=False):
    start=perf_counter()
    cfg=protocol()
    rows, paired=[],[]
    for seed in SETS[mode]:
        batch=annual(seed,folder/'cache',reset)
        rows.extend(batch)
        result=summary(batch)
        paired.append(dict(seed=seed, **{k:result['policies'][k]['benefit'] for k in POLICIES}))
        print(f'{seed} · {len(rows)} company-months',flush=True)
    report=dict(mode=mode,config=cfg,hash=digest(cfg),summary=summary(rows),paired=paired,rows=rows)
    save(folder/'report.json',report)
    atomic(folder/'policies.csv',spreadsheet(rows))
    try:
        commit=subprocess.check_output(['git','rev-parse','HEAD'],stderr=subprocess.DEVNULL).decode().strip()
    except (OSError,subprocess.CalledProcessError):
        commit='source archive'
    meta=dict(source=commit,python=platform.python_version(),seconds=round(perf_counter()-start,3),
              fresh=reset,seeds=SETS[mode],reportHash=digest(report),protocol=cfg,
              assumptions='Fictional USD cents. No customer data. One activation per company-month.',
              exclusions='Warm-up days, manual shocks and blind samples excluded. Missing origins counted separately.')
    atomic(folder/'manifest.json',json.dumps(meta,indent=2).encode())
    print(json.dumps(report['summary']['policies'],indent=2))
