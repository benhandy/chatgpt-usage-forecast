"""Reproduce proposals from the current book for every action and follow-up."""
from evidence.ingest import check
from evidence.follow import compare
from .portfolio import solve, VERSION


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
        return dict(result, initial=state)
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
