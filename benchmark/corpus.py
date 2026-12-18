"""Independent generation, normalized structural checks and content attestation."""
import base64
import json
from pathlib import Path

import annex
import layouts
from hashes import digest, encode, sha

HERE = Path(__file__).resolve().parent
SPLITS = {'dev': range(24), 'eval': range(24, 36), 'final': range(36, 49)}


def generate(split):
    for i in SPLITS[split]:
        name, fmt, *_ = annex.DESIGN if i == 48 else layouts.LAYOUTS[i]
        signature = annex.signature() if i == 48 else layouts.signature(i)
        for j in range(25):
            fact = annex.case(j) if i == 48 else layouts.case(i, j)
            assert fact['split'] == split and fact['layout'] == i and fact['index'] == j
            before = digest(fact)
            files, mapping = annex.render(fact) if i == 48 else layouts.render(fact)
            assert before == digest(fact) and files and mapping
            assert len(set(k for k, _ in files)) == len(files)
            assert all(k == Path(k).name and k not in ('', '.', '..') for k, _ in files)
            yield dict(fact=fact, design=name, format=fmt, structural=digest(signature),
                       coordinates=mapping, files=[(k, base64.b64encode(b).decode())
                                                   for k, b in files])


def semantic(bundle):
    result = {**bundle, 'files': [(k, sha(base64.b64decode(b))) for k, b in bundle['files']]}
    result['fact'] = {k: v for k, v in bundle['fact'].items() if k != 'marker'}
    return result


def certificate(split):
    keys = {k: set() for k in ('layout', 'org', 'invoice', 'economic', 'bundle')}
    cases, checks, mixes, modes, disposition = [], {}, {}, {}, {}
    for bundle in generate(split):
        fact = bundle['fact']
        values = sorted((r['currency'], r['amount']) for r in fact['rows'])
        for k in (fact['id'], fact['invoice'], digest(values)):
            if k in checks:
                raise ValueError('repeated ID, statement or economic vector')
            checks[k] = fact['id']
        for group, key in ((mixes, 'mix'), (modes, 'mode'), (disposition, 'disposition')):
            group[fact[key]] = group.get(fact[key], 0) + 1
        keys['layout'].add(bundle['structural'])
        keys['org'].add(fact['org'])
        keys['invoice'].add(fact['invoice'])
        keys['economic'].add(digest(values))
        keys['bundle'].add(digest([sha(base64.b64decode(b)) for _, b in bundle['files']]))
        cases.append(digest(semantic(bundle)))
    if len(keys['layout']) != len(SPLITS[split]) or len(keys['org']) != 8:
        raise ValueError('unexpected number of layouts or organizations')
    if len(keys['bundle']) != len(cases):
        raise ValueError('repeated documents')
    return (dict(count=len(cases), sha256=digest(cases), layouts=len(keys['layout']),
                 dispositions=disposition, mixes=mixes, modes=modes), keys)


def audit(splits):
    records, seen = {}, {}
    for split in splits:
        records[split], keys = certificate(split)
        for k, values in keys.items():
            if seen.setdefault(k, set()).intersection(values):
                raise ValueError(f'cross-partition leakage: {k}')
            seen[k].update(values)
    return records


def verify(splits):
    saved = json.loads((HERE / 'freeze.json').read_text())
    for name, checksum in saved['files'].items():
        if sha((HERE / name).read_bytes()) != checksum:
            raise ValueError(f'changed benchmark file: {name}')
    records = audit(splits)
    for split, record in records.items():
        if record != saved['partitions'][split]:
            raise ValueError(f'corpus mismatch: {split}')
    return records
