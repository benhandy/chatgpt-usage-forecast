"""Reproduce proposals from the current book for every action and follow-up."""
from evidence.ingest import check
from evidence.follow import compare
from .portfolio import solve, VERSION
from .engine import price, slower_rollout


def rollout_comparisons(view, plans):
    """Project the priced stress without changing an approvable plan or its digest."""
    rows = {r['id']: r for r in view['rows']}
    cases = {}
    for goal, plan in plans.items():
        if not plan or not plan['items']:
            continue
        fee, reductions, effects = 0, {}, {}
        for item in plan['items']:
            row = rows[item['id']]
            terms = row['assumptions']
            # A route or cleanup can round down to zero, eliminating its fee.
            change = price(row, dict(terms, **slower_rollout(terms)), item['action'])
            fee += change['fee']
            reductions[item['id']] = str(change['net'])
            # Report the actual cohort from the contract replay. Setup, rounding
            # and overlap mean multiplying displayed counts by .75 is incorrect.
            effects[item['id']] = dict(routed=change['routed'], skipped=change['skipped'],
                                       fallbacks=change['fallbacks'], fee=str(change['fee']),
                                       billDelta=str(item['net'] - change['net']))
        delta = plan['net'] - plan['stress']['Slower adoption']
        # Integer micro-USD strings also cover losses beyond JS safe integers.
        cases[goal] = dict(bill=str(plan['bill'] + delta), delta=str(delta),
                           headroom=str(plan['headroom'] - delta), fee=str(fee), reductions=reductions,
                           effects=effects)
    return cases


def included_work(view):
    """Only recommend leaving a cost alone if a priced switch actually incurs a fee."""
    largest = None
    for row in view['rows']:
        if row['pick'] or not row['plans'] or (largest and row['amount'] <= largest['amount']):
            continue
        terms = row['assumptions']
        units = row['requests'] * terms['baseUnits']
        if not 0 < units <= terms['pool']:
            continue
        for option in row['plans']:
            if (option['action'] == 'route' and option['routed'] and option['fee'] > 0
                    and option['before'] == option['after'] == row['amount'] > 0
                    and 0 <= units - option['freed'] <= terms['pool']):
                largest = dict(id=row['id'], amount=row['amount'], fee=option['fee'],
                               pool=terms['pool'], before=units, after=units-option['freed'])
    return largest


def decision(path, view, request):
    op = request['op']
    constraints = request['constraints']
    check(request.keys() >= {'op','snapshot','constraints'})
    check(request['snapshot'] == [view['fingerprint'], view['current']])
    result = solve(view, constraints)
    if op == 'plan':
        check(request.keys() == {'op','snapshot','constraints'})
        return result
    strategy = request['strategy']
    check(strategy in result['plans'])
    plan = result['plans'][strategy]
    fields = {k:v for k,v in request.items() if k not in ('snapshot','constraints','strategy')}
    if op == 'overview':
        from shadow.portfolio import handle
        check(set(fields) == {'op'})
        if plan is None and result['plans']['fewest'] is not None:
            strategy,plan = 'fewest',result['plans']['fewest']
        state = handle(path,view,constraints,strategy,plan,{'op':'state'},pricing=VERSION)
        return dict(result, initial=state, included=included_work(view),
                    rollouts=rollout_comparisons(view, result['plans']))
    if op == 'choice':
        from evidence.selected import investigate
        check(fields.keys() == ({'op','id','operation'} if fields.get('operation')=='show'
                                else {'op','id','operation','version'}))
        row = next((r for r in view['rows'] if r['id'] == fields['id']), None)
        check(row is not None)
        return investigate(path,view,row,plan,fields['operation'],fields.get('version'))
    if op == 'follow':
        check(fields.keys() == ({'op','scenario','raw'} if fields.get('scenario')=='upload'
                                 else {'op','scenario'}))
        check(plan and plan['items'])
        return compare(view,plan,fields['scenario'],fields.get('raw'))
    check(op in ('bundle-state','bundle-preview','bundle-approve','bundle-pause','bundle-rollback'))
    from shadow.portfolio import handle
    fields['op'] = op[7:]
    return handle(path,view,constraints,strategy,plan,fields,pricing=VERSION)
