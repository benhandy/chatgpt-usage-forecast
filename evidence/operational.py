"""Read ordinary operational exports. Separate row facts from receipt-bound advice."""
from datetime import datetime, timezone
import re

from opportunities.engine import ATTESTATIONS, validate
from .charges import SUPPORTED, fmt
from .follow import KINDS, SCOPE
from .ingest import COUNTS, check, code, day, money, normalize

REQUESTS = ('requests', 'requestcount', 'calls', 'totalrequests', 'originalcalls')
USAGE = {**dict.fromkeys(REQUESTS, 'requests'), 'tokens': 'tokens', 'totaltokens': 'tokens',
         'inputtokens': 'input tokens', 'outputtokens': 'output tokens',
         'credits': 'credits', 'creditsused': 'credits', 'seats': 'seats'}
ELIGIBLE = ('eligible', 'eligiblecalls', 'eligiblerequests')
SWITCHED = ('switched', 'switchedcalls', 'switchedrequests', 'routed', 'routedcalls')
TARGET = ('targetpercent', 'targetpct', 'plannedpercent', 'rolloutpercent', 'plannedpct',
          'targetpercentage', 'plannedpercentage', 'targetadoption', 'targetshare', 'plannedshare')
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
    if 'targetadoption' in row or 'targetshare' in row or 'plannedshare' in row:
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


def critical_rows(lines):
    """Safe coordinates for investigation, never expose case identifiers."""
    for number, row in lines:
        try:
            if (_flag(row['critical']) and _pass(_field(row, BASE))
                    and not _pass(_field(row, CANDIDATE))):
                yield number
        except (KeyError, ValueError):
            continue


def _quality(rows):
    lost = gained = flagged = incomplete = 0
    unknown = False
    for row in rows:
        try:
            critical = _flag(row['critical'])
        except KeyError:
            critical = None
        try:
            before = _pass(_field(row, BASE))
            after = _pass(_field(row, CANDIDATE))
        except (ValueError, KeyError):
            incomplete += 1
            unknown |= critical is True
            continue
        lost += before and not after
        gained += not before and after
        flagged += critical is True and before and not after
        unknown |= critical is None and before and not after
    ids = [r['caseid'] for r in rows if r.get('caseid')]
    if any('caseid' in r and not r['caseid'] for r in rows):
        return 'Missing case IDs. Pair counts are withheld.', bool(flagged), True
    if len(ids) != len({k.casefold() for k in ids}):
        return ('Repeated case IDs. Check for revisions or overlapping quality files. '
                'Pair counts are withheld.'), bool(flagged), True
    valid = len(rows) - incomplete
    detail = f'{valid:,} valid pair{"s" if valid != 1 else ""}'
    if valid:
        detail += (f' · {lost:,} new failure{"s" if lost != 1 else ""}'
                   f' · {gained:,} gain{"s" if gained != 1 else ""}')
    if incomplete:
        detail += f' · {incomplete:,} incomplete check{"s" if incomplete != 1 else ""}'
    return detail + '.', bool(flagged), unknown


def _link_status(deployments, routes, tests):
    """Report conflicts without treating partial overlap as identity."""
    if len(deployments) != 1 or len(routes) > 1:
        return 'Several records could apply. The reports are not linked.'
    change = deployments[0]
    missing = any(not change.get(k) for k in CHANGE)
    for group in (routes, tests):
        for row in group:
            for k in CHANGE:
                if not (change.get(k) and row.get(k)):
                    missing = True
                elif change[k] != row[k]:
                    reason = {'deploymentid':'Deployment IDs', 'project':'Projects',
                              'periodstart':'Service dates', 'periodendexclusive':'Service dates',
                              'provider':'Providers', 'account':'Accounts'}.get(k, 'Scopes')
                    return f'{reason} differ. The reports are not linked.'
    if missing:
        return 'The reports lack a complete shared scope and period. Read them separately.'
    try:
        started = _timestamp(change).date().isoformat()
        check(day(change['periodstart']) <= started < day(change['periodendexclusive']))
        check(_status(change) in DEPLOYED)
    except (ValueError, OverflowError):
        return 'Check the deployment status and effective time before linking the reports.'
    return ''


def _service_link(change, usage, lines):
    """Identify one scope without multiplying charges or inferring attribution."""
    if not all(change.get(k) for k in SCOPE_COLUMNS):
        return 'The bill and rollout lack a complete shared identifier and period.'
    try:
        ref = change['rowid']
        row, = (r for r in usage if r.get('rowid') == ref)
        line, = (r for r in lines if r.get('rowid') == ref and r.get('type') == 'service')
        _scope(row, row, SERVICE_FIELDS)
        _scope(change, row, DEPLOY_FIELDS)
        _scope(line, row, INVOICE_FIELDS)
        check(row['currency'] in SUPPORTED and _status(change) in DEPLOYED)
        check(day(row['periodstart']) <= _timestamp(change).date().isoformat()
              < day(row['periodendexclusive']))
        check(sum(all(r.get(k) == row[k] for k in ('provider', 'product', 'account'))
                  for r in usage) == 1)
        count = _count(_field(row, REQUESTS))
        amount = money(line['amount'])
        if row.get('servicecost') and amount != money(row['servicecost']):
            return 'Service cost differs between usage and invoice. Check the charge.'
    except (KeyError, ValueError, OverflowError):
        return 'No unique service line links this rollout to the usage records.'
    return (f'{count:,} requests and one {fmt(amount, row["currency"])} service line '
            'share the recorded rollout scope.')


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
        detail, failure, unknown = _quality(tests)
        facts.append(detail)
        if failure:
            critical = True
            facts.insert(0, 'A previously passing critical case now fails.')
        elif unknown:
            critical = True
            facts.insert(0, 'Incomplete checks leave the critical failure status unknown.')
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
    if len(deployments) == 1 and usage and tables.get('invoice'):
        link = _service_link(deployments[0], usage, tables['invoice'])
        if critical or routes:
            facts.append(link)
        else:
            detail = link + ' ' + detail
    if deployments and (routes or tests):
        conflict = _link_status(deployments, routes, tests)
        if conflict:
            detail = conflict + ' ' + detail
    return dict(summary=facts[0] if facts else '', detail=detail,
                next=action, facts=facts[1:], critical=critical)


# A single UTC reporting window and one independently priced route are supported.
# All scope columns must agree. A blank optional identifier only matches a blank.
SCOPE_COLUMNS = ('rowid', 'periodstart', 'periodendexclusive', 'provider', 'product',
                 'account', 'project', 'workflow', 'model')
HEADER = ('workspace', 'source', 'revision', 'recorded', 'periodstart',
          'periodendexclusive', 'currency')
CHANGE = (*SCOPE_COLUMNS, 'deploymentid', 'newmodel')


def _same(a, b, fields):
    check(all(a[k] == b[k] for k in fields))


# Ordinary previews tolerate additional columns. A saved comparison has a
# narrower vocabulary. Every context field and alias must agree with the one
# service record, and additional dates or unknown semantics stop the join.
CONTEXT_FIELDS = {*SCOPE_COLUMNS, *HEADER, 'team', 'owner'}
ALIASES = {
    'vendor':'provider', 'providerid':'provider', 'productid':'product',
    'accountid':'account', 'billingaccountid':'account', 'projectid':'project',
    'workspaceid':'workspace', 'workflowid':'workflow', 'modelid':'model',
    'baselinemodel':'model', 'sourcemodel':'model', 'modelname':'model',
    'currencycode':'currency', 'billingcurrency':'currency', 'ccy':'currency',
    'ownerid':'owner', 'teamid':'team',
}
SERVICE_FIELDS = {'unit', 'servicecost', 'servicetotal', *(k.replace('_', '') for k in COUNTS)}
INVOICE_FIELDS = {'lineid', 'amount', 'type'}
DEPLOY_FIELDS = {'deploymentid', 'newmodel', *WHEN, *TARGET, 'status', 'active'}
ROUTING_FIELDS = {'deploymentid', 'newmodel', *ELIGIBLE, *SWITCHED, 'returns', 'fallbacks',
                  'returnedcalls', 'skipped', 'protectedtouched', 'termsconfirmed',
                  'remainingcovered', 'extrafeemicros'}
QUALITY_FIELDS = {'deploymentid', 'newmodel', 'tested', 'dataset', 'region', 'rubric',
                  *ATTESTATIONS, 'caseid', *BASE, *CANDIDATE, 'critical',
                  'baselinems', 'candidatems', 'fallbackms'}


def _scope(row, service, fields):
    _same(row, service, SCOPE_COLUMNS)
    for key, value in row.items():
        if key in fields:
            continue
        target = ALIASES.get(key, key)
        check(target in CONTEXT_FIELDS and value == service[target])


def _services(rows, original, reconciled):
    head = rows[0]
    evidence = dict(schema='spend-1', source=head['source'], workspace=head['workspace'],
                    revision=_count(head['revision']), recorded=head['recorded'],
                    start=head['periodstart'], end=head['periodendexclusive'],
                    currency=head['currency'], rows=[])
    check(all(evidence[k] == original[k] for k in ('source', 'workspace', 'currency')))
    check(evidence['start'] == original['end'] and evidence['revision'] > original['revision']
          and evidence['recorded'] >= original['recorded'])
    # The service-only statement is independent of the all-in invoice footer.
    # A missing or disputed footer must also block economics in follow.compare.
    if reconciled is True and head.get('servicetotal'):
        evidence['statement'] = head['servicetotal']
    by_id = {}
    for row in rows:
        _same(row, head, HEADER)
        _scope(row, row, SERVICE_FIELDS)
        check(row.get('servicetotal') == head.get('servicetotal'))
        rid = row['rowid']
        check(rid not in by_id)
        by_id[rid] = row
        item = dict(id=rid, amount=row['servicecost'])
        for name in (*SCOPE, 'unit'):
            if row.get(name):
                item[name] = row[name]
        for name in COUNTS:
            value = row.get(name.replace('_', ''))
            if value:
                item[name] = _count(value)
        evidence['rows'].append(item)
    normalize(evidence)
    return evidence, by_id


def _lines(rows, services):
    lines = []
    used = set()
    for row in rows:
        rid = row['rowid']
        _scope(row, services[rid], INVOICE_FIELDS)
        check(row['currency'] == services[rid]['currency'])
        key = code(row['lineid'])
        kind = row['type'].lower()
        check(kind in KINDS and key not in used)
        used.add(key)
        lines.append(dict(id=key, row=rid, kind=kind, amount=row['amount']))
    return lines


def _evaluation(rows, change, terms, service):
    if not rows:
        return None
    head = rows[0]
    check(len(rows) <= 5000)
    context = dict(baseline=head['model'], candidate=head['newmodel'], workflow=head['workflow'],
                   dataset=head['dataset'], region=head['region'], rubric=head['rubric'])
    evaluation = dict(**context, tested=day(head['tested']), pairs=[])
    confirmed = True
    for row in rows:
        _same(row, change, CHANGE)
        _scope(row, service, QUALITY_FIELDS)
        _same(row, head, ('tested', 'dataset', 'region', 'rubric'))
        # Scope and sampling declarations apply to every row. Never infer them
        # from a large sample or a successful result. Retain unqualified losses.
        confirmed &= all(row.get(key) and _flag(row[key]) for key in ATTESTATIONS)
        evaluation['pairs'].append(dict(
            id=row['caseid'], base=_pass(_field(row, BASE)),
            candidate=_pass(_field(row, CANDIDATE)), critical=_flag(row['critical']),
            baseMs=_count(row['baselinems']), candidateMs=_count(row['candidatems']),
            fallbackMs=_count(row['fallbackms'])))
    if confirmed:
        evaluation['validation'] = dict(context, **dict.fromkeys(ATTESTATIONS, True))
    validate(dict(terms, evaluation=evaluation))
    return evaluation


def _observed(tables, original, saved, service):
    item, = saved['plan']['items']
    change, = tables['deployment']
    check('targetadoption' not in change)  # Informal target is for display only.
    counts, = tables['routing']
    rid = item['id']
    old = next(row for row in original['evidence']['rows'] if row['id'] == rid)
    terms = original['terms'][rid]
    check(item['action'] == 'route' and terms['independent'])
    check(service['rowid'] == rid and all(service.get(k) == old.get(k) for k in SCOPE))
    _scope(change, service, DEPLOY_FIELDS)
    _scope(counts, service, ROUTING_FIELDS)
    _same(counts, change, CHANGE)
    check(_status(change) in DEPLOYED and change['newmodel'] == terms['evaluation']['candidate'])
    selection = saved.get('selection', {})
    check(_target(change) == selection.get('percent', terms['rollout']))
    effective = _timestamp(change)
    # The price engine resolves activation to whole UTC days. Never credit
    # a full day to a partial day or a change predating a real approval.
    check(effective.time().isoformat() == '00:00:00')
    check(original['evidence']['source'] == 'synthetic-import' or effective.timestamp() >= saved['at'])
    started = effective.date().isoformat()
    check(change['periodstart'] <= started < change['periodendexclusive'])
    eligible, switched = _counts(counts)
    check(eligible == _count(service['eligible']) and switched > 0 and 100 * switched % eligible == 0)
    returned = _count(_field(counts, ('returns', 'fallbacks', 'returnedcalls')))
    check(returned <= switched and _count(counts['skipped']) == 0)
    touched = _count(counts['protectedtouched'])
    check(touched <= _count(service['protected']))
    evaluation = _evaluation(tables.get('quality'), change, terms, service)
    obs = dict(row=rid, action='route', started=started, active=_flag(change['active']),
               baseline=change['model'], candidate=change['newmodel'],
               percent=100 * switched // eligible, eligible=eligible, switched=switched,
               skipped=0, returns=returned, protectedTouched=touched, lostTasks=None,
               evaluation=evaluation, termsConfirmed=_flag(counts['termsconfirmed']),
               remainingCovered=_flag(counts['remainingcovered']),
               extraFee=_count(counts['extrafeemicros']) if counts.get('extrafeemicros') else None)
    implemented = dict(row=rid, action='route', reference=code(change['deploymentid']))
    return implemented, obs


def assess(tables, original=None, saved=None, *, reconciled=None):
    """Return public row facts and an optional private input for follow.compare.

    Only the local archive for the exact original can supply saved. A document
    returned here is never authority and must run through the archived engine.
    """
    public = _describe(tables)
    if not (original and saved and tables.get('invoice') and tables.get('usage')):
        return public, None
    try:
        check(saved['policy'] == 'strict-v1')
        evidence, services = _services(tables['usage'], original['evidence'], reconciled)
        lines = _lines(tables['invoice'], services)
        item, = saved['plan']['items']
        service = services[item['id']]
        check(any(line['row'] == item['id'] and line['kind'] == 'service' for line in lines))
        doc = dict(schema='follow-2', receipt=saved['digest'], evidence=evidence,
                   simulated=evidence['source'] == 'synthetic-import', lines=lines,
                   implemented=[], observations=[])
    except (ValueError, KeyError, OverflowError):
        public['facts'].append('Check service IDs, scope, statement and dates against the original.')
        return public, None
    if tables.get('deployment') and tables.get('routing'):
        try:
            implemented, obs = _observed(tables, original, saved, service)
        except (ValueError, KeyError, OverflowError, StopIteration):
            public['facts'].append('The operational reports could not be linked to one approved rollout.')
        else:
            doc.update(implemented=[implemented], observations=[obs])
            if tables.get('quality') and not public['critical']:
                public.update(detail='Matched the rollout and call counts to a saved decision.',
                              next='Review the comparison')
    return public, doc
