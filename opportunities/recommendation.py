"""Bounded one-record decisions. Prices and eligibility always come from the server."""
from evidence.ingest import check
from lab.protocol import digest
from . import advice, portfolio

# Above this many actionable records keep the ledger usable and price on demand.
MAX_RECORDS = 256


def _validate(view, settings, preference):
    check(view.get('policy') == 'strict-v1' and 'selection' not in view)
    portfolio.validate(view, settings)
    advice.validate(preference)
    if not preference['explicit']:
        check(view['budget'] is None and settings['budget'] == view['amount']
              and settings['reserve'] == 0, 'Check the budget source.')


def _decision(view, row, settings, preference):
    answer = advice.recommend(view, row, settings, preference)
    # Stable across display changes. Recompute at review rather than trusting the
    # browser's ranking, prices, objective or any stale selection.
    proof = digest(['advice-1', view['policy'], view['fingerprint'],
                    settings, preference, answer])
    return dict(answer, proof=proof)


def answers(view, request):
    check(set(request) == {'op', 'snapshot', 'constraints', 'preference', 'id'})
    check(request['snapshot'] == [view['fingerprint'], view['current']])
    settings, preference = request['constraints'], request['preference']
    _validate(view, settings, preference)
    key = request['id']
    if key is not None:
        record = next((r for r in view['rows'] if r['id'] == key), None)
        check(record is not None)
        rows = [record]
    else:
        rows = [r for r in view['rows'] if r.get('assumptions')]
        if len(rows) > MAX_RECORDS:
            return dict(limited=True, decisions=[])
    decisions = [_decision(view, r, settings, preference) for r in rows]
    return dict(limited=False, decisions=sorted(decisions, key=advice.rank))


def review(view, row, basis, item):
    check(isinstance(basis, dict) and set(basis) == {'constraints', 'preference', 'proof'})
    settings, preference = basis['constraints'], basis['preference']
    _validate(view, settings, preference)
    check(row['id'] not in settings['exclude'])
    check(settings['ceiling'] is None or item['fee'] <= settings['ceiling'])
    result = _decision(view, row, settings, preference)
    check(basis['proof'] == result['proof'], 'The decision changed. Reopen the workflow.')
    return result
