"""Match trusted cohorts only. Prices are supplied by the contract calculator."""
import re

MAX_MONEY = 2**53 - 1
IDENTIFIER = re.compile(r'[A-Za-z0-9._:/-]{1,128}')
LABEL = re.compile(r'[A-Za-z0-9._:/ +()-]{1,80}')
SECRET_PREFIXES = ('sk-', 'sk_', 'bearer ', 'ghp_', 'github_pat_', 'akia')
COUNTS = ('calls', 'routable', 'protected', 'duplicates', 'overlap', 'fallbacks')
AMOUNTS = ('before', 'after', 'fee')
FIELDS = {'scope', 'evidence', 'owner', 'model', 'candidate', 'action', 'budget', *COUNTS, *AMOUNTS}


def check(ok, message='Invalid shadow inputs. Check scope, amounts and traffic counts.'):
    if not ok:
        raise ValueError(message)


def identifier(value):
    check(isinstance(value, str) and IDENTIFIER.fullmatch(value))
    check(not value.lower().startswith(SECRET_PREFIXES))
    return value


def validate(data):
    """Accept a server-calculated offer. Do not accept a request body as an offer."""
    check(isinstance(data, dict) and data.keys() <= FIELDS)
    s = {**dict.fromkeys(COUNTS, 0), 'candidate': '', **data}
    for k in ('scope', 'evidence'):
        identifier(s.get(k))
    action = s.get('action')
    check(action in ('route', 'clean', 'both'))
    route, clean = action != 'clean', action != 'route'
    for k in ('model', 'owner', 'candidate'):
        label = s.get(k)
        if k == 'candidate' and not route and label == '':
            continue
        check(isinstance(label, str) and label.strip() and label == label.strip() and LABEL.fullmatch(label))
        check(not label.lower().startswith(SECRET_PREFIXES))
    for k in COUNTS:
        check(type(s[k]) is int and 0 <= s[k] <= 10**9)
    for k in AMOUNTS:
        check(type(s.get(k)) is int and 0 <= s[k] <= MAX_MONEY)
    if 'budget' in s:
        check(type(s['budget']) is int and 0 < s['budget'] <= MAX_MONEY)
    check(s['before'] > s['after'] + s['fee'], 'No positive net benefit after fees.')
    check(s['overlap'] <= min(s['duplicates'], s['routable']))
    check(s['routable'] + s['duplicates'] - s['overlap'] + s['protected'] <= s['calls'])
    if clean:
        check(s['duplicates'] > 0)
    if route:
        check(s['routable'] > (s['overlap'] if clean else 0) and s['model'] != s['candidate'])
    check(s['fallbacks'] <= (s['routable'] - (s['overlap'] if clean else 0) if route else 0))
    return s


def decision(spec, *, protected=False, duplicate=False, routable=False, reserved=None):
    """Only the mock gateway supplies cumulative projected usage for cap checks."""
    if protected:
        return 'allow'
    if duplicate and spec['action'] in ('clean', 'both'):
        return 'would-suppress'
    budget = spec.get('budget')
    if budget and reserved is not None and reserved > budget:
        return 'would-limit'
    if routable and spec['action'] in ('route', 'both'):
        return 'would-route'
    if budget and reserved is not None and 5 * reserved >= 4 * budget:
        return 'would-warn'
    return 'allow'


def replay(s):
    """Evaluate disjoint cohorts. There is no request ordering in aggregate evidence."""
    counts = {}
    protected, overlap = s['protected'], s['overlap']
    dup, route = s['duplicates'] - overlap, s['routable'] - overlap
    ordinary = s['calls'] - protected - overlap - dup - route
    for size, flags in ((protected, dict(protected=True)), (overlap, dict(duplicate=True, routable=True)),
                        (dup, dict(duplicate=True)), (route, dict(routable=True)), (ordinary, {})):
        if size:
            label = decision(s, **flags)
            counts[label] = counts.get(label, 0) + size
    skipped, routed = counts.get('would-suppress', 0), counts.get('would-route', 0)
    return dict(total=s['calls'], eligible=skipped+routed, routed=routed, skipped=skipped,
                fallbacks=s['fallbacks'], protected=protected, decisions=counts,
                attempts=s['calls']-skipped+s['fallbacks'], net=s['before']-s['after']-s['fee'])
