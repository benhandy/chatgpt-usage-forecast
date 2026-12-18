"""Independent cross-corpus comparison on trusted synthetic generators. No product imports."""
import base64
import hashlib
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def vector(rows):
    return digest(sorted((r['currency'], str(Decimal(r['amount']).normalize()) if r['amount'] else '')
                         for r in rows))


def historical(source):
    """Separate process to avoid two independent ledger.py modules shadowing one another."""
    b = source.resolve() / 'benchmark'
    sys.path[:0] = [str(b), str(b / 'reseal')]
    import run_reseal as previous
    import corpus
    sys.path.append(str(Path(__file__).parent))
    from readback import shape
    previous.validated(('reseal',))  # Includes first corpus certificates.
    for split in (*corpus.SPLITS, 'reseal'):
        bundles = previous.generate() if split == 'reseal' else corpus.generate(split)
        for bundle in bundles:
            fact = bundle['fact']
            design = fact['layout']
            sig = (previous.designs.signature(design) if split == 'reseal' else
                   previous.annex.signature() if design == 48 else previous.layouts.signature(design))
            yield dict(id=fact['id'], invoice=fact['invoice'], org=fact['org'], design=design,
                       shape=None if fact['mode']=='unsafe' else digest(
                           shape(base64.b64decode(bundle['files'][0][1]), bundle['format'])),
                       fields=sig['fields'], vector=vector(fact['rows']), split=split,
                       documents=[hashlib.sha256(base64.b64decode(s)).hexdigest()
                                  for _, s in bundle['files']])


def audit(source, cases, index):
    old = json.loads(subprocess.check_output([sys.executable, '-I', '-B', __file__, str(source)]))
    if len(old) != 1825 or len(set(x['design'] for x in old)) != 73:
        raise ValueError('Expected 1,825 earlier exports across 73 designs')
    synonyms = dict(account='org', line='id', kind='role')
    def roles(row):
        return sorted(synonyms.get(field, field) for field in row if field != 'alt')

    new = []
    for case, item in zip(cases, index, strict=True):
        rows = [r for table in case['data']['tables'] for r in table['rows']
                if r['kind'] in ('service', 'subscription', 'credit', 'tax', 'adjustment')]
        top = rows[0]
        new.append(dict(id=case['id'], org=top['account'], invoice=top['invoice'],
                        shape=item['shape'], fields=roles(top), vector=vector(rows), documents=[item['sha256']]))

    checks = {}
    for key in ('id', 'invoice', 'org', 'vector', 'documents', 'fields'):
        values, prior = ({digest(x[key]) for x in group} for group in (new, old))
        checks[key] = dict(fresh=len(values), previous=len(prior), overlap=len(values & prior))
        if key != 'fields' and (len(values) != len(new) or values & prior):
            raise ValueError(f'Collision in {key}')
    # Count coarser overlap after stripping away arbitrary contextual metadata.
    mask = {'org', 'id', 'role', 'invoice', 'date', 'project', 'period', 'currency', 'amount'}
    by_split = {}
    for split in sorted({x['split'] for x in old}):
        subset = [x for x in old if x['split'] == split]
        groups = {}
        for x in subset:
            groups.setdefault(tuple(sorted(mask.intersection(x['fields']))), set()).add(x['design'])
        overlapping = [x for x in new if tuple(x['fields']) in groups]
        by_split[split] = dict(previous=len(subset), coarse_role_overlap_cases=len(overlapping),
                               prior_designs=sorted(set().union(*(groups[tuple(x['fields'])]
                                                                  for x in overlapping))))
    old_shapes = {v['shape'] for v in old} - {None}
    matches = [i for i in new if i['shape'] in old_shapes]
    coarse = dict(fresh_comparable=sum(i['shape'] is not None for i in new),
                  previous_comparable=sum(i['shape'] is not None for i in old),
                  matching_cases=len(matches), matching_shapes=len({i['shape'] for i in matches}))
    return dict(coarse_grammar=coarse, prior_count=len(old), comparison=checks, projected_roles=by_split,
                prior_sha256=digest(old))


if __name__ == '__main__':
    print(json.dumps(list(historical(Path(sys.argv[1])))))
