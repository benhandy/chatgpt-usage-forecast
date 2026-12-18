"""Whole-percentage replays and single-intervention views over a validated book."""
from evidence.ingest import check
from lab.protocol import digest
from .engine import price, sensitivity
from .portfolio import exact


def _record(view, key, action):
    check(view.get('policy') == 'strict-v1' and 'selection' not in view)
    check(action in ('clean', 'route', 'both'))
    row = next((r for r in view['rows'] if r['id'] == key), None)
    check(row and row.get('assumptions'), 'Check eligibility and independent contract terms.')
    return row


def _step(view, row, action, percent):
    terms = dict(row['assumptions'], rollout=percent)
    item = price(row, terms, action)
    stress = sensitivity(row, terms, item)
    for value in item.values():
        if type(value) is int:
            exact(value)
    # Include all-in amounts and whole-bill exposure, even on losing steps.
    for net in (item['net'], *stress.values()):
        exact(net)
        exact(view['amount'] - net)
    return terms, item, stress


def curve(view, request):
    """Explore hypothetical adoption, even above the supplied rollout or before quality clears."""
    check(request.keys() == {'op', 'snapshot', 'id', 'action'} and request['op'] == 'trial')
    check(request['snapshot'] == [view['fingerprint'], view['current']])
    action = request['action']
    row = _record(view, request['id'], action)
    if action != 'clean':
        check(row['eligible'])
    if action != 'route':
        check(row['duplicates'] and row['assumptions']['attested'])
    if action == 'both':
        check(any(p['action'] == action for p in row['plans']))

    steps = []
    for percent in range(101):
        _, item, stress = _step(view, row, action, percent)
        steps.append(dict(item, stress=stress))
    first = next((i for i, step in enumerate(steps) if step['net'] > 0), None)
    return dict(steps=steps, first=first)


def _fingerprint(view, selection):
    # The suffix lets a read-only archive recover the percentage when two
    # different levels round to the same cohort. The digest binds it as well.
    key = digest(['trial-1', view['policy'], view.get('simulated', False), selection])
    return f"{key}-{selection['percent']}"


def archive(view, selection):
    """Bind a historical lookup without requiring today's eligibility or creating a plan."""
    check(view.get('policy') == 'strict-v1' and 'selection' not in view)
    check(isinstance(selection, dict) and selection.keys() in (
        {'id', 'action', 'percent', 'base'}, {'id', 'action', 'percent', 'base', 'basis'}))
    check(selection['base'] == view['fingerprint'], 'The underlying evidence changed.')
    check(selection['action'] in ('clean', 'route', 'both'))
    check(type(selection['percent']) is int and 1 <= selection['percent'] <= 100)
    check(any(r['id'] == selection['id'] for r in view['rows']))
    scoped = dict(view, fingerprint=_fingerprint(view, selection), selection=dict(selection))
    scoped.pop('legacyFingerprint', None)
    return scoped


def select(view, selection):
    """Keep every charge but expose just the requested eligible change to the solver."""
    scoped = archive(view, selection)
    action, percent = selection['action'], selection['percent']
    row = _record(view, selection['id'], action)
    check(any(p['action'] == action for p in row['plans']), 'Unsupported change.')
    check(percent <= row['assumptions']['rollout'], 'Outside the supplied rollout.')
    terms, item, stress = _step(view, row, action, percent)
    check(item['net'] > 0, 'No positive invoice benefit after setup.')
    if action == 'both':
        check(item['skipped'] and item['routed'], 'Only one action changes calls at this rollout.')

    if 'basis' in selection:
        from .recommendation import review
        scoped['recommendation'] = review(view, row, selection['basis'], item)

    rows = []
    for r in view['rows']:
        if not r['plans']:
            rows.append(r)
            continue
        hold = [p for p in r['plans'] if p['action'] == 'hold']
        if r is row:
            # A rounded extra fallback at the original rollout can make that
            # step unprofitable even when a smaller cohort clears setup.
            reasons = [why for why in r['reasons'] if why != 'No positive invoice benefit after fees']
            rows.append(dict(r, pick=item, plans=hold + [item], assumptions=terms, sensitivity=stress,
                             reasons=reasons, projection=None, investigate=False))
        else:
            rows.append(dict(r, pick=None, plans=hold, sensitivity={}))
    residual = None if view['budget'] is None else max(0, view['amount'] - item['net'] - view['budget'])
    return dict(scoped, rows=rows, benefit=item['net'], residual=residual)


def recover(view, spec):
    """Identify a one-action trial receipt when the operator reloads its base file."""
    if view.get('policy') != 'strict-v1' or 'selection' in view:
        return None
    _, _, suffix = spec['snapshot'].partition('-')
    if not suffix or len(suffix) > 3 or not suffix.isdecimal() or not 1 <= int(suffix) <= 100:
        return None
    items = spec['plan']['items']
    if len(items) != 1:
        return None
    intent = dict(base=view['fingerprint'], percent=int(suffix),
                  id=items[0]['id'], action=items[0]['action'])
    if 'basis' in spec:
        intent['basis'] = spec['basis']
    if _fingerprint(view, intent) == spec['snapshot']:
        return intent
    return None
