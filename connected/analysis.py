"""Only typed, scoped financial facts may leave the local process."""
from base64 import b64decode
from datetime import date, timedelta
from decimal import Decimal
import re

from evidence import ordinary, tables
from evidence.ingest import check, normalize
from .credits import credits
from .registry import digest


def spend(package, rule):
    doc = normalize(package['payload'])
    check([doc['workspace']] == rule['workspaces'] and doc['revision'] == package['revision'])
    check(doc['start'][:7] == package['period'] and
          date.fromisoformat(doc['end']) == date.fromisoformat(package['through']) + timedelta(days=1))
    unit = doc['currency']
    amount = doc['totals']['amount']
    days = doc['coverage']
    text = f"{days['represented']} of {days['days']} days have records."
    return dict(status='reported',headline=f'{unit} {amount}',caption='in supplied costs',
                detail=text, action='Check the statement before treating usage as payable.',
                facts=['A separate usage report is never added to invoice charges.'],
                rows=[dict(label='Reported costs',value=f'{unit} {amount}')],
                metrics={'reported':dict(value=amount,unit=unit,authority='usage report')})


def bill(package, rule):
    data = package['payload']
    check(set(data) == {'file','sha256','workspace'} and [data['workspace']] == rule['workspaces'])
    raw = b64decode(data['file'], validate=True)
    check(len(raw) <= tables.MAX_BYTES and digest(raw) == data['sha256'])
    check(all(item.get('workspace', data['workspace']) == data['workspace']
              for item in rule.get('crosswalk', [])))
    with tables.limited():
        view = ordinary.review([raw], crosswalk=rule.get('crosswalk'), workspace_scope=data['workspace'])[0]
    missing = dict(status='needs_evidence', headline='Check the bill', caption='No balance confirmed',
                   detail='The file needs a closer look before we can verify the total.',
                   action='Review the source in Workspace.', facts=[], rows=[], metrics={})
    # A partial amount is explicitly confined to the detail rows. Never treat
    # a secondary summary as corroboration when its invoice key is missing.
    line = view.get('partial', view)
    if view.get('conflict') == 'printed_totals':
        return dict(missing, status='disputed', headline='Two charge totals',
                    detail='The detail and the statement print different totals for the same invoice.',
                    action='Ask the issuer for the current statement before relying on either figure.')
    if view.get('conflict') == 'invoice_reference':
        return dict(missing, status='disputed', headline='Invoice mismatch',
                    detail='The statement and the invoice reference disagree. No balance was confirmed.',
                    action='Check the invoice number, account and revision with the issuer.',
                    facts=['A matching amount cannot resolve conflicting identifiers.',
                           'No payment, spending limit or invoice mapping was changed.'])
    # Failed checks and questions have no verified coverage. Their source
    # messages can include amounts, identifiers or competing readings.
    if view.get('conflict'):
        headline = {
            'product': 'Line price mismatch', 'subtotal': 'Subtotal mismatch',
            'payable': 'Balance mismatch', 'invoice': 'Invoice number mismatch',
            'internal': 'Invoice ID mismatch', 'account': 'Account mismatch',
        }.get(view['conflict'], 'Statement mismatch')
        return dict(missing, status='disputed', headline=headline,
                    detail='The statement contains conflicting evidence.',
                    action='Check the original in Workspace and request a correction from the issuer.')
    if view['items'][0].get('question', {}).get('key') == 'numbers':
        return dict(missing, headline='Check the number format',
                    detail='The amounts depend on how the numbers are read.',
                    action='Open the original in Workspace and confirm the decimal mark against a known price.')
    if not (view['ready'] or 'partial' in view) or 'total' not in line:
        return missing
    if line.get('from_date') and line.get('to_date'):
        check(package['period'] + '-01' <= line['from_date'] <= line['to_date'] <= package['through'])
    else:
        missing['detail'] = 'The supplied rows do not establish a service period for this review.'
        return missing
    unit, amount = line['currency'], line['total']
    gap = view.get('residual')
    settled = bool(view.get('reconciled')) and gap is None and view['ready']
    status = 'checked' if settled else 'disputed' if gap is not None else 'reported'
    metric = 'charges' if settled else 'lines'
    metrics = {metric:dict(value=amount,unit=unit,authority='checked' if settled else 'supplied lines')}
    rows = [dict(label='New charges' if settled else 'Supplied lines', value=f'{unit} {amount}')]
    facts = [f"Covered dates · {line['from_date']} to {line['to_date']}.",
             'Printed totals are checks. They add no new spending.']
    # Export only generated coordinates, closed category names and monetary
    # values. Never pass through arbitrary notes or spreadsheet labels.
    trail = []
    for note in view['items'][0]['notes']:
        if re.fullmatch(r'(?:Sheet [0-9]+ · )?Row [0-9]+ · (?:service|credit|tax|discount|setup|fixed|adjustment) '
                        r'−?(?:[$]|[A-Z]{3} )[0-9,.]+', note):
            trail.append(note)
    if trail:
        facts.extend(trail[:10])
    action = 'Compare like-for-like periods before attributing a change.'
    detail = 'These lines alone cannot establish a balance due.'
    if view.get('due_authority') == 'printed only' and gap is None:
        detail = view['detail']
        facts.extend(view['facts'][-1:])
        action = 'Ask for the account history. The printed balance is unverified.'
        status = 'partial'
    elif settled:
        detail = 'The charge lines agree with the printed statement.'
        if 'due' in view:
            metrics['due'] = dict(value=view['due'],unit=unit,authority='checked payable')
            rows = [dict(label=r['label'], value=r['amount']) for r in view['bridge']]
            detail = view['detail']
        if 'contested' in view:
            facts.append('Arithmetic checks do not authorize payment.')
        if view.get('contested'):
            status = 'disputed'
            action = 'Resolve the included dispute with the issuer before relying on the balance.'
            for entry in metrics.values():
                entry['authority'] = 'arithmetic checked, includes disputed item'
        if 'crosswalk' in rule:
            facts.append('The invoice link depends on an operator-supplied reference. Equal amounts alone cannot prove identity.')
    elif gap is not None:
        # A calculation needs its printed comparator, even when that
        # control sits on a different tab. Admit only generated locations.
        for control in view.get('discrepancies', [])[-1:]:
            location = control['label']
            if re.fullmatch(r'(?:Sheet [0-9]+ · row |Row )[0-9]+(?: · column [A-Z]+)?'
                            r' · printed (?:total|subtotal|group subtotal|amount due)', location):
                facts.append(f"{location} {control['amount']}")
        metrics['gap'] = dict(value=gap,unit=unit,authority='calculated minus printed')
        rows.append(dict(label='Calculated less printed',value=f'{unit} {gap}'))
        detail = view['detail']
        action = 'Check the printed amount with the issuer before using this bill.'
    elif line is not view:
        status = 'partial'
        detail = line['detail']
        action = 'Request the missing reference or scope from the issuer.'
    return dict(status=status, headline=f'{unit} {amount}', caption='in new charges' if settled else 'in supplied lines',
                detail=detail, action=action, rows=rows, metrics=metrics, facts=facts)


def analyze(package, rule):
    kind = package['kind']
    if kind == 'credits':
        return credits(package, rule)
    return (bill if kind == 'bill' else spend)(package, rule)


def compare(result, budget):
    """A hypothetical comparison must never mutate the prepared source."""
    key = 'overage' if result['status'] == 'estimate' else 'charges'
    value = result['metrics'].get(key)
    check(value is not None and value['unit'] == 'USD' and result['status'] in ('estimate','checked'))
    diff = Decimal(value['value']) - Decimal(budget)
    result['metrics']['difference'] = dict(value=format(diff,'f'),unit='USD',authority='scenario')
    result['rows'].append(dict(label=f'{key.capitalize()} less budget',value=f'USD {diff:f}'))
    result['facts'].append(f'This USD {budget} budget applies to {key} only.')
