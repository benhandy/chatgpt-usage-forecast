"""Read ordinary operational exports. Separate row facts from receipt-bound advice."""
from datetime import datetime, timezone
import re

from .ingest import check, code, day

REQUESTS = ('requests', 'requestcount', 'calls', 'totalrequests', 'originalcalls')
USAGE = {**dict.fromkeys(REQUESTS, 'requests'), 'tokens': 'tokens', 'totaltokens': 'tokens',
         'inputtokens': 'input tokens', 'outputtokens': 'output tokens',
         'credits': 'credits', 'creditsused': 'credits', 'seats': 'seats'}
ELIGIBLE = ('eligible', 'eligiblecalls', 'eligiblerequests')
SWITCHED = ('switched', 'switchedcalls', 'switchedrequests', 'routed', 'routedcalls')
TARGET = ('targetpercent', 'targetpct', 'plannedpercent', 'rolloutpercent', 'plannedpct',
          'targetpercentage', 'plannedpercentage', 'targetshare', 'plannedshare')
WHEN = ('effectiveat', 'deployedat', 'effectivetime', 'timestamp')
BASE = ('baselinepass', 'baselinepassed', 'basepass')
CANDIDATE = ('candidatepass', 'candidatepassed')
ENDED = ('rolledback', 'rollback', 'ended', 'reverted', 'disabled')
DEPLOYED = ('deployed', 'success', 'succeeded', 'successful', 'active', 'completed')


def role(headers):
    """Classify normalized keys. The billing reader handles amount columns first."""
    fields = set(headers)
    kinds = []
    if fields.intersection(BASE) and fields.intersection(CANDIDATE):
        kinds.append('quality')
    if fields.intersection(SWITCHED) and fields.intersection(ELIGIBLE):
        kinds.append('routing')
    if ('status' in fields and fields.intersection(WHEN + TARGET)
            and fields.intersection(('deploymentid', 'releaseid', 'newmodel', 'destinationmodel',
                                     'tomodel', 'candidatemodel', *TARGET))):
        kinds.append('deployment')
    if len(kinds) == 1:
        return kinds[0]
    if not kinds and fields.intersection(USAGE):
        return 'usage'
    return None


def _field(row, keys):
    found = [k for k in keys if k in row]
    check(len(found) == 1 and row[found[0]])
    return row[found[0]]


def _count(value):
    check(re.fullmatch('[0-9]{1,16}', value) and int(value) <= 10**15)
    return int(value)


def _flag(value):
    return {'true': True, 'yes': True, '1': True, 'false': False, 'no': False,
            '0': False}[value.lower()]


def _pass(value):
    if value.lower() in ('pass', 'passed'):
        return True
    if value.lower() in ('fail', 'failed'):
        return False
    return _flag(value)


def _timestamp(row):
    value = _field(row, WHEN)
    check(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}'
                       r'(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])',
                       value) and not value.endswith('-00:00'))
    return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(timezone.utc)


def _target(row):
    value = _field(row, TARGET)
    if 'targetshare' in row or 'plannedshare' in row:
        check(value.endswith('%'))
    number = _count(value.removesuffix('%'))
    check(number <= 100)
    return number


def _status(row):
    return re.sub(r'[ _-]', '', row.get('status', '').lower())


def _counts(row):
    eligible = _count(_field(row, ELIGIBLE))
    switched = _count(_field(row, SWITCHED))
    check(switched <= eligible)
    return eligible, switched


def _usage(rows):
    if len(rows) > 1:
        return f'{len(rows):,} usage records. Units and scopes are kept separate.'
    row = rows[0]
    counts = []
    for column, unit in USAGE.items():
        if row.get(column):
            try:
                counts.append(f'{_count(row[column]):,} {unit}')
            except ValueError:
                counts.append(f'Unclear {unit}')
    return ' · '.join(counts) + '.' if counts else 'Usage counts are missing.'


def _deployment(rows):
    if any(_status(r) in ENDED for r in rows):
        return 'The log includes an ended or rolled-back change.'
    if len(rows) != 1:
        return f'{len(rows):,} deployment records. No single rollout selected.'
    row = rows[0]
    if _status(row) not in (*DEPLOYED, 'scheduled', 'planned', 'pending'):
        return 'Deployment success is unconfirmed.'
    try:
        return f'The rollout target was {_target(row)}%.'
    except ValueError:
        return 'The rollout target is unclear.'


def _routing(rows):
    if len(rows) != 1:
        return f'{len(rows):,} routing records. Shares are kept separate.'
    row = rows[0]
    try:
        eligible, switched = _counts(row)
        phrase = f'Routing counts show {switched:,} of {eligible:,} eligible calls switched'
        if eligible and 100 * switched % eligible == 0:
            phrase += f' ({100 * switched // eligible}%)'
        if any(k in row for k in ('returns', 'fallbacks', 'returnedcalls')):
            returned = _count(_field(row, ('returns', 'fallbacks', 'returnedcalls')))
            check(returned <= switched)
            phrase += f', with {returned:,} returns'
        return phrase + '.'
    except ValueError:
        return 'Check eligible calls, switches and returns in the routing report.'


def _quality(rows):
    lost = gained = flagged = unclear = 0
    for row in rows:
        try:
            before = _pass(_field(row, BASE))
            after = _pass(_field(row, CANDIDATE))
            lost += before and not after
            gained += not before and after
            flagged += _flag(row['critical']) and before and not after
        except (ValueError, KeyError):
            unclear += 1
    detail = (f'{len(rows):,} paired records · {lost:,} new failure{"s" if lost != 1 else ""}'
              f' · {gained:,} gain{"s" if gained != 1 else ""}.')
    if unclear:
        detail += f' {unclear:,} incomplete checks.'
    return detail, bool(flagged)


def _describe(tables):
    usage, deployments, routes, tests = (tables.get(k, []) for k in
                                         ('usage', 'deployment', 'routing', 'quality'))
    facts = []
    critical = False
    if usage:
        facts.append(_usage(usage))
    if deployments:
        facts.insert(0, _deployment(deployments))
        if len(deployments) == 1:
            try:
                moment = _timestamp(deployments[0])
                facts.append(f'Effective {moment:%Y-%m-%d %H:%M:%S} UTC.')
            except (ValueError, OverflowError):
                facts.append('Confirm the effective time with its UTC offset.')
    if routes:
        facts.insert(0, _routing(routes))
        for row in routes:
            try:
                if _count(row.get('protectedtouched', '')):
                    critical = True
                    facts.insert(0, 'Routing records report protected calls affected.')
                    break
            except ValueError:
                pass
    if tests:
        detail, failure = _quality(tests)
        facts.append(detail)
        if failure:
            critical = True
            facts.insert(0, 'A previously passing critical case now fails.')
    if critical:
        detail = 'Review the affected checks and confirm which deployment is active.'
        action = 'Check the affected rollout'
    elif deployments and not routes:
        detail = 'We can’t tell how much traffic actually moved.'
        action = 'Add routing counts'
    elif routes and not tests:
        detail = 'Counts alone cannot establish service quality or savings.'
        action = 'Add paired quality checks'
    elif (routes or tests) and not deployments:
        detail = 'Confirm the rollout and its scope before linking these records.'
        action = 'Add deployment records'
    elif tests:
        detail = 'These are separate reports. A saved decision and matching scope are needed for advice.'
        action = 'Check the original decision and pricing terms'
    elif tables.get('invoice'):
        detail = 'Usage adds context. It does not add a charge.'
        action = 'Add deployment records'
    else:
        detail = 'Usage alone cannot establish a billed amount.'
        action = 'Add an invoice'
    return dict(summary=facts[0] if facts else '', detail=detail,
                next=action, facts=facts[1:], critical=critical)


def assess(tables, original=None, saved=None, *, reconciled=None):
    """Only caller-validated local history can supply the comparison receipt."""
    public = _describe(tables)
    if not (original and saved and tables.get('invoice') and tables.get('usage')):
        return public, None
    return public, None
