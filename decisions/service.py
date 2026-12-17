"""Local replay transactions. A rewind is read-only until the latest stage or a fresh run."""
import hashlib
import json

from operations import transaction, get, put
from .analysis import check, integer, summarize, validate, spikes
from .fixtures import CASES, fixture
from .optimizer import search, sensitivity
from .plans import freeze, review, update
from .ownership import DEFAULT_LIMITS, limits, allocate
from .closing import invoice


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def handle(path, req):
    op = req.get('op', 'read')
    if op == 'example':
        return fixture()
    if op in ('preview', 'import'):
        src = validate(req['source'])
        token = digest(src)
        if op == 'preview':
            return dict(metrics=summarize(src), token=token)
        check(token == req.get('token'), 'Preview this file again.')
    case, stage = req.get('case', 'June'), req.get('stage', 0)
    check(case in (*CASES, 'Imported') and integer(stage, 0, 3))
    with transaction(path) as db:
        if op == 'import':
            case, stage = 'Imported', 0
            put(db, 'source:'+token, src)
            put(db, 'imported', token)
            op = 'read'
        key = case
        if case == 'Imported':
            token = get(db, 'imported')
            check(token and stage == 0, 'Import a June 20 snapshot first. Future observations are unavailable.')
            key += token
            src = get(db, 'source:'+token)
        else:
            src = fixture(case, stage)
        run = get(db, 'run:'+key, 1)
        name = f'{key}:{run}'
        state = get(db, name, dict(plans=[], allocations=[], rules=[], alerts={}, last=0, version=0))
        revision = f"{name}:{state['version']}"
        if op == 'status':
            return dict(current=req.get('version') == revision)
        if op != 'read':
            check(req.get('version') == revision, 'This case changed. Reload before continuing.')
        if op == 'restart':
            put(db, 'run:'+key, run+1)
            return dict(restarted=True)
        check(op in ('read', 'model', 'save', 'transition', 'allocate', 'undo', 'limits', 'inspect', 'sensitivity'))
        m = summarize(src)
        valid = m['complete'] and case != 'Stale'
        rewind = stage < state['last']
        editable = valid and not rewind
        if op not in ('read', 'model', 'inspect'):
            check(editable, 'Return to the current complete stage to make changes.')
        m.update(valid=valid, rewind=rewind, spikes=spikes(src) if valid else [])
        if op == 'sensitivity':
            return sensitivity(src, m, case, req['options'], req['low'], req['high'])
        model = None
        if valid and stage < 2:
            model = search(src, m, case, req.get('options', {}))
        if op == 'model':
            return dict(model=model)
        if op == 'save':
            check(model and len(state['plans']) < 100, 'Cannot save in this stage or run.')
            state['plans'].append(freeze(req, model, m, stage))
        if op == 'transition':
            check(integer(req['index'], 0, len(state['plans'])-1))
            update(state['plans'][req['index']], stage, m['through'], req['status'], req['reason'])
        plans = [review(p, src, m, stage) for p in state['plans'] if p['stage'] <= stage]
        allocations = [e for e in state['allocations'] if e['stage'] <= stage]
        rules = [e for e in state['rules'] if e['stage'] <= stage]
        active = allocations[-1]['rule'] if allocations else None
        applied = rules[-1]['rule'] if rules else DEFAULT_LIMITS
        if op == 'allocate':
            check(isinstance(req.get('allocation'), dict), 'Choose an allocation rule.')
        if op == 'limits':
            check(isinstance(req.get('limits'), dict), 'Choose limits.')
        if op in ('inspect', 'allocate'):
            active = req.get('allocation', active)
        if op == 'undo':
            check(allocations, 'No allocation to undo.')
            active = allocations[-1]['previous']
        if op in ('inspect', 'limits'):
            applied = req.get('limits', applied)
        result = allocate(src, active)
        checks = limits(src, applied)
        if op == 'inspect':
            return dict(allocation=result['totals'], checks=checks)
        if op in ('allocate', 'undo'):
            allocations.append(dict(stage=stage, rule=active,
                                    previous=allocations[-1]['rule'] if allocations else None))
            state['allocations'] = allocations
        if op == 'limits':
            rules.append(dict(stage=stage, rule=applied))
            state['rules'] = rules
        bill = invoice(src, req.get('variant', 'Standard')) if valid and stage == 3 else None
        dirty = op != 'read' or stage > state['last']
        if editable:
            for row in checks:
                if row['crossed']:
                    identity = digest([row[k] for k in ('owner', 'scope', 'limit')])
                    if identity not in state['alerts']:
                        state['alerts'][identity] = dict(row, stage=stage)
                        dirty = True
        if dirty:
            state['last'] = max(stage, state['last'])
            state['version'] += 1
            put(db, name, state)
            revision = f"{name}:{state['version']}"
        return dict(case=case, cases=CASES, stage=stage, run=run, version=revision, metrics=m,
                    budget=src['budget'], model=model, plans=plans, invoice=bill, checks=checks,
                    limits=applied, rules=rules, allocation=active, allocations=allocations,
                    alerts=[a for a in state['alerts'].values() if a['stage'] <= stage], **result)
