"""Independent Decimal recomputation and overlap checks. No product imports."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from itertools import chain
import json
import re

import earlier_writer
import ledger
import readback


def insist(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def account(c):
    """Rebuild every amount from rows, without using the integer ledger's totals."""
    t = c['truth']
    rows = list(chain.from_iterable(s['rows'] for s in c['data']['tables']))
    base = [r for r in rows if r['kind'] in ('service', 'subscription')]
    assertive = t['evidence'] in ('auto', 'one', 'two')
    chosen = t['answers'].get('basis', 'A')
    scale = 1000 if t['answers'].get('notation') == 'grouping' else 1
    col = 'amount' if chosen == 'A' else 'alt'
    insist(t['factor'] == scale and t['selected'] == col, 'decision encoding')
    insist(bool(t['answers'].get('basis')) == all('alt' in r for r in base), 'column evidence')
    insist(bool(t['answers'].get('notation')) == c['data']['style'].startswith('ambiguous'), 'notation evidence')
    if 'notation' in t['answers']:
        insist(all(re.fullmatch(r'[1-9]\d{0,2}\.\d{3}', r[k]) for r in rows
                   for k in ('amount','alt') if k in r), 'non-ambiguous token')
    if 'basis' in t['answers']:
        delta = sum(D(r['amount'])-D(r['alt']) for r in base)
        insist((delta == 0) == ('equal_total' in t['family']), 'basis sum')
        insist(any(r['amount'] != r['alt'] for r in base), 'unnecessary basis choice')
    subtotal = sum(D(r[col]) for r in base)
    adjusted = subtotal + sum(D(r[col]) for r in rows if r['kind'] in ('tax','credit','adjustment'))
    insist(adjusted * scale == D(t['current']), 'recomputed charges')
    controls = {r['kind']:D(r['amount']) for r in rows if r['kind'] in
                ('total', 'subtotal','prior balance','payment applied to prior balance', 'amount due')}
    discrepancies = []
    for kind, computed in (('total',adjusted), ('subtotal',subtotal)):
        if kind in controls and controls[kind] != computed:
            discrepancies.append(computed - controls[kind])
    if 'amount due' in controls:
        old = controls['prior balance']
        paid = controls['payment applied to prior balance']
        due = adjusted + old + paid
        insist(old == D(t['previous']) and paid == D(t['payment']) and old > -paid > 0, 'carry forward')
        if due != controls['amount due']:
            discrepancies.append(due - controls['amount due'])
        if assertive:
            insist(D(t['due']) == due, 'payable')
    else:
        insist(t['due'] is None, 'unexpected payable')
    insist(discrepancies == ([D(t['gap'])] if t['evidence'] == 'dispute' else []), 'gap check')
    invoice_ids = {tuple(r.get(k) for k in ('invoice', 'account', 'currency','revision')) for r in rows}
    periods = {(r.get('period') or r.get('date'))[:7] for r in rows if r.get('period') or r.get('date')}
    mismatch = len(invoice_ids) > 1 or len(periods) > 1
    insist(mismatch == (t['evidence'] == 'incompatible'), 'scope')
    insist(t['period'] in periods and base[0]['currency'] == t['currency'], 'period or currency')
    duplicate = len({r['line'] for r in base}) < len(base)
    insist(duplicate == (t['evidence'] == 'unanswerable'), 'line identity')
    insist((c['data']['style']=='unsafe') == (t['evidence']=='unsafe'), 'unsafe class')
    if assertive:
        insist(t['authority'] == ('billed' if 'total' in controls else 'lines'), 'authority')
        insist(D(t['amount']) == adjusted*scale, 'amount')
    else:
        insist(t['amount'] is t['authority'] is None, 'unexpected answer')


def signatures(c, item):
    source = [r for s in c['data']['tables'] for r in s['rows'] if r['kind'] in
              ('service','subscription','credit','tax','adjustment')]
    vector = sorted((r['currency'],str(D(r['amount']).normalize())) for r in source)
    return dict(id=c['id'], invoice=source[0]['invoice'], account=source[0]['account'],
                financial_vector=digest(vector), document=item['sha256'], shape=item['shape'],
                fingerprint=item['fingerprint'], exact=item['exact'],
                roles=digest(sorted(source[0])), family=c['truth']['family'], design=c['design'])


def earlier():
    for c in ledger.cases(earlier_writer.EARLIER_SEED):
        payload = {k:c[k] for k in ('design', 'index', 'id', 'data')}
        _, raw, meta = earlier_writer.describe(payload)
        info, = meta['files']
        info.update(fingerprint=meta['fingerprint'], exact=meta['exact_fingerprint'])
        info['shape'] = None if c['data']['style']=='unsafe' else digest(readback.shape(raw, info['format']))
        yield signatures(c, info)


def overlap(cases, items):
    old = list(earlier())
    new = [signatures(c, item) for c, item in zip(cases, items, strict=True)]
    comparisons = {}
    for key in new[0]:
        if key == 'design':
            continue
        now, prev = ({s[key] for s in group} - {None} for group in (new,old))
        comparisons[key] = dict(previous=len(prev), fresh=len(now), unique_overlap=len(prev & now),
                                matching_cases=sum(s[key] in prev for s in new))
    per_design = []
    for d in range(24):
        part = [x for x in items if x['layout'] == d]
        record = dict(design=d, primary=len(part), related=sum(bool(x['repeat']) for x in part))
        for key in ('shape','fingerprint','exact'):
            record[key] = sorted(Counter(x[key] for x in part if x[key] is not None).values(), reverse=True)
        per_design.append(record)
    return dict(previous_count=len(old), previous_digest=digest(old), comparison=comparisons,
                repeats_by_design=per_design)
