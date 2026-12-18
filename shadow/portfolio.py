"""A single atomic portfolio receipt backed by the same rules as single-workflow replay."""
from operations import transaction
from opportunities.portfolio import STRATEGIES
from . import registry as rules
from .policy import check, validate

SCHEMA = 'shadow-portfolio-1'
FIELDS = {'state': set(), 'preview': set(), 'approve': {'token'},
          'pause': {'version'}, 'rollback': {'version'}}
REFRESH = 'The plan or a member rule changed. Review the current selection.'


def selection(view, rows, constraints, strategy, plan, pricing):
    """Only the server calls this, with a fresh solve over the validated view."""
    from opportunities.service import offer
    check(strategy in STRATEGIES)
    items, scopes = [], set()
    if plan and plan['items']:
        for action in plan['items']:
            row = rows.get(action['id'])
            check(row and row['pick'] and row['scope'] not in scopes)
            check(row['id'] not in constraints['exclude'])
            scopes.add(row['scope'])
            # Do not reuse row.pick for the action. It is the highest-net choice,
            # which can be very different from a minimum-setup portfolio.
            chosen = next((p for p in row['plans'] if p['action'] == action['action']), None)
            check(chosen and all(action[k] == v for k, v in chosen.items()))
            evidence = rules.digest([view['fingerprint'], row['pick'], row['reasons']])
            spec = validate(offer(dict(row, pick=chosen), evidence))
            items.append(dict(id=row['id'], workflow=row['workflow'], spec=spec))
        check(plan['fee'] == sum(it['spec']['fee'] for it in items))
        check(plan['net'] == sum(it['net'] for it in plan['items']))
        check(plan['bill'] == view['amount'] - plan['net'])
        check(constraints['ceiling'] is None or plan['fee'] <= constraints['ceiling'])
    scope = rules.digest([SCHEMA, view['workspace'], view['source'], view['currency']])
    return dict(scope='portfolio:' + scope, strategy=strategy, constraints=constraints,
                **({'basis': view['selection']['basis']} if 'recommendation' in view else {}),
                snapshot=view['fingerprint'], pricing=pricing, plan=plan, items=items,
                **{k: view[k] for k in ('workspace', 'source', 'revision', 'currency',
                                        'start', 'end', 'amount', 'simulated')})


def status_of(db, rows, spec, stamp, receipt, status):
    if not receipt:
        return 'none'
    check(receipt.get('schema') == SCHEMA, 'Unknown portfolio receipt format.')
    if receipt['ruleUntil'] <= stamp:
        return 'expired'
    if any(receipt['spec'][k] != spec[k] for k in ('snapshot', 'pricing', 'simulated')):
        return 'stale'
    for member in receipt['rules']:
        rule = member['receipt']
        row = rows[member['id']]
        evidence = rules.digest([spec['snapshot'], row['pick'], row['reasons']])
        if rule['spec']['evidence'] != evidence:
            return 'stale'
        version, current, state, _ = rules.latest(db, row['scope'])
        # A later individual pause or rollback must not be mistaken for a
        # portfolio edit even when it happens to restore an identical receipt.
        if (version != rule['version'] + int(status == 'paused')
                or current != rule or state != status):
            return 'changed'
    return status


def state(db, rows, spec, stamp):
    scope = spec['scope']
    version, receipt, status, key = rules.latest(db, scope)
    status = status_of(db, rows, spec, stamp, receipt, status)
    # Preserve the event trail without returning a prior file's owners, names
    # or prices. Even expired approvals need this check.
    if receipt and any(receipt['spec'][k] != spec[k] for k in ('snapshot','simulated')):
        receipt = None
    selected = bool(receipt and receipt['spec']['selection'] == rules.digest(spec))
    conflicts = []
    versions = {}
    for member in spec['items']:
        rule = member['spec']
        v, current, original, _ = rules.latest(db, rule['scope'])
        versions[member['id']] = v
        if rules.effective(current, original, stamp, rule['evidence']) == 'active':
            conflicts.append(member['id'])
    history = []
    for step, op, at, original, raw in db.execute(
            '''SELECT version, operation, at, status, receipt FROM shadow_events
               WHERE scope=? ORDER BY version DESC LIMIT 50''', (scope,)):
        original_receipt = rules.decode(raw, scope, original) or {}
        history.append(dict(version=step, operation=op, at=at, status=original,
                            ruleVersion=original_receipt.get('version')))
    result = dict(version=version, receipt=receipt, status=status, selected=selected,
                  history=history, conflicts=conflicts,
                  canRollback=selected and status in ('active', 'paused'))
    return result, key, versions


def commit(db, spec, version, stamp, key):
    until = rules.consume(db, key, spec, version, stamp, SCHEMA)
    members = []
    for item in spec['items']:
        replay = rules.activate(db, item['spec'], item['version'], stamp, until,
                                portfolio=dict(scope=spec['scope'], version=version+1))
        members.append(dict(id=item['id'], receipt=replay))
    receipt = dict(schema=SCHEMA, mode='shadow', spec=spec, version=version+1,
                   rules=members, at=stamp, ruleUntil=until)
    receipt['digest'] = rules.digest(receipt)
    rules.record(db, spec['scope'], version+1, stamp, 'approve', receipt, 'active', key)


def handle(path, view, constraints, strategy, plan, request, *, pricing='portfolio-1', now=None):
    """Request carries only intent and a version or token, never prices or actions."""
    op = request['op']
    check(op in FIELDS and request.keys() == {'op'} | FIELDS[op])
    rows = {r['id']: r for r in view['rows']}
    spec = selection(view, rows, constraints, strategy, plan, pricing)
    with transaction(path) as db:
        stamp = rules.clock(now)
        result, last, versions = state(db, rows, spec, stamp)
        if op == 'state':
            return result
        check(spec['items'], 'No changes selected.')
        version = result['version']
        if op in ('pause', 'rollback'):
            check(type(request['version']) is int and request['version'] == version
                  and result['canRollback'], REFRESH)
            for member in spec['items']:
                rule = member['spec']
                rules.transition(db, rule['scope'], versions[member['id']], op, rule['evidence'], stamp)
            paused = op == 'pause'
            rules.record(db, spec['scope'], version+1, stamp, op,
                         result['receipt'] if paused else None, 'paused' if paused else 'none')
        else:
            if op == 'approve':
                token = request['token']
                check(isinstance(token, str) and len(token) == 48)
                key = rules.digest(token)
                if key == last:
                    check(result['selected'] and result['status'] == 'active', REFRESH)
                    return result
            check(result['status'] not in ('active', 'paused') and not result['conflicts'],
                  'Resolve the previous portfolio or active member rules first.')
            bound = dict(spec, current=view['current'], selection=rules.digest(spec),
                         items=[dict(i, version=versions[i['id']]) for i in spec['items']])
            if op == 'preview':
                return rules.quote(db, bound, version, stamp, SCHEMA)
            commit(db, bound, version, stamp, key)
        return state(db, rows, spec, stamp)[0]
