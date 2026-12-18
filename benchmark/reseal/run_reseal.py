"""Offline fresh confirmation. Reuse the pinned public benchmark's runner and scorer."""
import base64
import csv
import io
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
PARENT = next(d for d in (HERE.parent, HERE.parent / 'public-benchmark', HERE.parent / 'benchmark')
              if (d / 'corpus.py').is_file() and (d / 'ledger.py').is_file())
sys.path.insert(0, str(PARENT))

import annex
import corpus
import designs
import layouts
import run
from hashes import digest, sha

FILES = ('commitment.json', 'protocol.md', 'designs.py', 'run_reseal.py', 'README.md')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def generate():
    for number, (name, fmt, *_) in designs.DESIGNS.items():
        signature = digest(designs.signature(number))
        for index in range(25):
            fact = designs.case(number, index)
            before = digest(fact)
            documents, mapping = designs.render(fact)
            require(before == digest(fact) and documents and mapping, 'fact mutation or empty bundle')
            yield dict(fact=fact, design=name, format=fmt, structural=signature,
                       coordinates=mapping, files=[(name, base64.b64encode(data).decode())
                                                   for name, data in documents])


def decoded_tables(data, fmt):
    """Read source records back from the delivered bytes for location checks."""
    if fmt == 'xlsx':
        sheets = {}
        with ZipFile(io.BytesIO(data)) as doc:
            index = ElementTree.fromstring(doc.read('xl/workbook.xml'))
            for n, item in enumerate(index.findall('.//{*}sheet'), 1):
                sheet = sheets[item.attrib['name']] = []
                xml = ElementTree.fromstring(doc.read(f'xl/worksheets/sheet{n}.xml'))
                for r in xml.findall('.//{*}row'):
                    cells = [''] * 26
                    for c in r:
                        cells[ord(c.attrib['r'][0]) - 65] = ''.join(c.itertext())
                    sheet.append(cells)
        return sheets
    if fmt in ('json', 'jsonl'):
        records = (json.loads(data) if fmt == 'json' else
                   [json.loads(line) for line in data.splitlines()])
        return {'': records}
    encoding = 'utf-16' if data.startswith(b'\xff\xfe') else 'utf-8-sig'
    return {'': list(csv.reader(io.StringIO(data.decode(encoding), newline=''),
                               delimiter='\t' if fmt == 'tsv' else ','))}


def validate(bundle):
    bill = bundle['fact']
    mode, key = bill['mode'], bill['id']
    (name, raw), = run.decoded(bundle)
    require(Path(name).name == name and bill['month'][:4] in ('2021', '2022', '2023'), key)
    coords = bundle['coordinates']
    wanted = sorted(c['ledger_index'] for c in coords if 'ledger_index' in c)
    require(wanted == list(range(len(bill['rows']))), key)
    if mode == 'unsafe':
        require(coords[-1]['action'] == 'reject document' and bill['expected'] == 'hold', key)
        return
    tables = decoded_tables(raw, bundle['format'])
    headers, seen, sums, controls = {}, set(), Counter(), {}
    marked = False
    for c in coords:
        tab, n = c['sheet'], c['row']
        require(c['file'] == name and (tab, n) not in seen, key)
        seen.add((tab, n))
        cells = tables[tab][n - 1]
        if c['role'] == 'header':
            headers[tab] = cells
        if 'column' not in c:
            continue
        row = cells if isinstance(cells, dict) else dict(zip(headers[tab], cells))
        require(list(row)[c['column'] - 1] == c['value_field'], key)
        value = str(row[c['value_field']]).replace('(', '-').replace(')', '')
        require(row['Invoice ID'] == c['statement'] and row['Line type'] == c['role'], key)
        if 'ledger_index' not in c:
            require(Decimal(value) == Decimal(c['amount']) and row['Currency'] == c['units'], key)
            controls[(c['role'], c['project'])] = Decimal(value)
            continue
        r = bill['rows'][c['ledger_index']]
        marked |= row.get('Internal note') == bill['marker']
        require(row['Line ID'] == r['id'] and row['Project'] == r['project']
                and row['Service date'][:10] == r['date'] and r['date'][:7] == bill['month'], key)
        if mode in ('near', 'unknown', 'support', 'scale'):
            require('Currency' not in row, key)
        else:
            require(row['Currency'] == r['currency'], key)
        if mode == 'support':
            require(c['value_field'] == 'Usage credits consumed', key)
            continue
        if r['amount'] == '':
            require(value == '' and mode == 'missing', key)
            continue
        observed = Decimal(value) / (100 if mode == 'cents' else 1)
        require(observed == Decimal(r['amount']), key)
        if mode == 'dual':
            require(c['value_field'] == ('Amount A' if bill['answer'] == 1 else 'Amount B'), key)
        if mode in ('dual', 'list'):
            alt = str(row[c['alternative']]).replace('(', '-').replace(')', '')
            require(Decimal(alt) == Decimal(r['alt']), key)
        sums[r['project']] += observed / (100 if bill['answer'] == 'cents' else 1)
    require(marked and len(seen) == sum(map(len, tables.values())), key)
    if bill['total'] is not None:
        total = sum(sums.values())
        require(total == Decimal(bill['total']), key)
        if bill['printed']:
            require(total - controls['Invoice total', ''] == Decimal(bill['residual'] or 0), key)
        if bill['due']:
            require(controls['Amount due', ''] == total + controls['Prior balance', '']
                    + controls['Payment on prior balance', ''] == Decimal(bill['due']), key)
    if mode in ('scoped', 'revision', 'sections'):
        label = 'Project subtotal' if mode == 'scoped' else 'Invoice total'
        require(all(controls[label, p] == sums[p] for p in 'AB'), key)


def audit():
    commit = json.loads((HERE / 'commitment.json').read_bytes())
    require(sha(designs.SEED.encode()) == commit['seed_sha256'], 'seed')
    require(sha((HERE / 'protocol.md').read_bytes()) == commit['protocol'], 'protocol')
    for name, expected in commit['parent'].items():
        require(sha((PARENT / name).read_bytes()) == expected, name)
    parent = json.loads((PARENT / 'freeze.json').read_bytes())
    for name, expected in parent['files'].items():
        require(sha((PARENT / name).read_bytes()) == expected, name)
    prior = {}
    for split in corpus.SPLITS:
        record, values = corpus.certificate(split)
        require(parent['partitions'][split] == record, split)
        for label, items in values.items():
            prior.setdefault(label, set()).update(items)
    old = {tuple(layouts.signature(n)['fields']) for n in layouts.LAYOUTS}
    old.add(tuple(annex.signature()['fields']))
    new = {tuple(designs.signature(n)['fields']) for n in designs.DESIGNS}
    require(len(new) == 24 and not old.intersection(new), 'base roles')
    fresh = {k: set() for k in prior}
    cases, ids, counts = [], set(), {k: Counter() for k in ('mode', 'mix', 'disposition', 'family')}
    for b in generate():
        f = b['fact']
        validate(b)
        require(f['id'] not in ids, f['id'])
        ids.add(f['id'])
        values = sorted((r['currency'], r['amount']) for r in f['rows'])
        fresh['layout'].add(b['structural'])
        fresh['org'].add(f['org'])
        fresh['invoice'].add(f['invoice'])
        fresh['economic'].add(digest(values))
        fresh['bundle'].add(digest([sha(data) for _, data in run.decoded(b)]))
        for label in counts:
            counts[label][f[label]] += 1
        cases.append(digest(corpus.semantic(b)))
    sizes = {k: len(v) for k, v in fresh.items()}
    require(sizes == dict(layout=24, org=8, invoice=600, economic=600, bundle=600), 'duplicate')
    for label, items in fresh.items():
        require(not prior[label].intersection(items), label)
    require(len(cases) == 600 and len(counts['family']) == 12, 'population')
    return dict(count=len(cases), sha256=digest(cases), layouts=len(new), distinct=sizes,
                dispositions=counts['disposition'], mixes=counts['mix'], modes=counts['mode'],
                families=counts['family'])


def validated(splits):
    require(splits == ('reseal',), 'unsupported split')
    freeze = json.loads((HERE / 'freeze.json').read_bytes())
    require(freeze['files'] == {name: sha((HERE / name).read_bytes()) for name in FILES},
            'script or protocol changed')
    record = audit()
    require(freeze['partitions']['reseal'] == record, 'corpus changed')
    return {'reseal': record}, generate()


if __name__ == '__main__':
    # Reuse the frozen command line, redaction, baseline pin, adapters, scorer
    # and report generation. Only the source of case bundles changes.
    run.PARTITIONS = ('reseal',)
    run.validated = validated
    if not any(a == '--split' or a.startswith('--split=') for a in sys.argv):
        sys.argv.extend(['--split', 'reseal'])
    run.main()
