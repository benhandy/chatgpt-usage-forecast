"""Fictional, reproducible operator packages. Never consult a user's environment."""
import base64
import csv
from datetime import date
import json
import os
from pathlib import Path

from benchmark.workbook import workbook
from workspace_api import midnight
from .registry import digest

EX = Path(__file__).resolve().parents[1] / 'examples'
SAMPLES = ('april', 'bridge', 'conflict', 'missing', 'may')


def package(name):
    period = '2025-05' if name == 'may' else '2025-04'
    kind = 'bill' if name in ('bridge','conflict') else 'credits'
    rule = dict(kind=kind,period=period,workspaces=['north'],complete_pool=kind=='credits',
                metrics='full',file=name+'.json')
    doc = dict(version=1,kind=kind,period=period,through=period+'-14',revision=1,source=name)
    if kind == 'bill':
        scope = ['Harbor', 'A7', '1', period]
        labels = ['Issuer','Account','Revision','Billing month']
        lines = [labels+['Invoice ID','Line ID','Service date','Type','Amount','Currency']]
        for line, cost in enumerate(('124.60','81.98','-6.58'),1):
            lines.append(scope+['0007',str(line),period+'-04','Credit' if line==3 else 'Service',cost,'USD'])
        summary = [labels+['Invoice number','Type','Amount','Currency']]
        number = 'INV-7' if name == 'bridge' else 'INV-8'
        for term, cost in [('Current charges','200'),('Previous balance','34'),('Prior payment','-19'),('Amount due','215')]:
            summary.append(scope+[number,term,cost,'USD'])
        raw = workbook({'Usage':lines,'Statement':summary})
        doc['payload'] = dict(workspace='north',file=base64.b64encode(raw).decode(),sha256=digest(raw))
        rule['crosswalk'] = [dict(issuer='Harbor',account='A7',revision='1',period=period,
                                  currency='USD',invoice_id='0007',invoice_number='INV-7',
                                  provenance='operator-record-3')]
    else:
        with (EX/'daily-credits.csv').open() as f:
            days = list(csv.DictReader(f))[:14]
        plan = json.loads((EX/'plan.json').read_bytes())
        if name == 'may':
            plan.update(cycle_start='2025-05-01',cycle_end='2025-05-31')
            days = [dict(date=period+f'-{i:02}',credits='360') for i in range(1,15)]
            doc['revision'] = 2
        if name == 'missing':
            days.pop(4)
        rule['workspaces'].append('south')
        raw_rows, other = [], []
        for row in days:
            t = midnight(date.fromisoformat(row['date']))
            part = int(row['credits']) // 2
            raw_rows.append(dict(start_time=t,end_time=t+86400,user_id=None,totals=dict(credits=str(part))))
            other.append(dict(date=row['date'],credits=str(int(row['credits'])-part)))
        pages = [dict(data=raw_rows[:7],cursor=None,has_more=True,next_page='second'),
                 dict(data=raw_rows[7:],cursor='second',has_more=False,next_page=None)]
        doc['payload'] = dict(plan=plan,workspaces=[dict(workspace='north',pages=pages),
                                                    dict(workspace='south',days=other)])
    return rule, doc


def save(path, record):
    fd = os.open(path,os.O_WRONLY | os.O_CREAT | os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as out:
        json.dump(record,out,indent=2)


def fixtures(root):
    policy = root/'policy.json'
    sources = {}
    for name in SAMPLES:
        rule, doc = package(name)
        save(root/rule['file'],doc)
        sources[name] = rule
    save(policy,dict(version=1,organization='fictional',sources=sources))
    return policy
