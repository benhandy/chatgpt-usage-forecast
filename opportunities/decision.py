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
    if op == 'follow':
        check(fields.keys() == ({'op','scenario','raw'} if fields.get('scenario')=='upload'
                                 else {'op','scenario'}))
        check(plan and plan['items'])
        return compare(view,plan,fields['scenario'],fields.get('raw'))
    check(op in ('bundle-state','bundle-preview','bundle-approve','bundle-pause','bundle-rollback'))
    from shadow.portfolio import handle
    fields['op'] = op[7:]
    return handle(path,view,constraints,strategy,plan,fields,pricing=VERSION)
