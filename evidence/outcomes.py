"""Receipt-bound, read-only post-rollout advice. Never authorizes a rule."""
from datetime import datetime, date, timezone
from decimal import Decimal

from decisions.quality import CEILING
from opportunities.continuation import forecast
from opportunities.engine import price, settlement
from opportunities.portfolio import exact, validate
from .ingest import check
from .observations import assess, overlaps, result

PRIORITY = ('rollback', 'pause', 'review', 'expand', 'hold')
WORK = ('requests', 'outcomes', 'protected', 'eligible', 'duplicates', 'overlap',
        'failures', 'retries', 'units', 'unit', 'cached', 'uncached')


def _total(later, lines):
    from .follow import _micros
    if later['totals']['statement_delta'] != '0' or later['coverage']['days'] != later['coverage']['represented']:
        return None
    total = 0
    for row in later['rows']:
        posted = lines.get(row['id'], {})
        if posted.get('service') != _micros(row['amount']):
            return None
        total += sum(posted.values())
    return exact(total)


def _per(cost, successes):
    if cost is None or not successes:
        return None
    return int(round(Decimal(cost) / successes))


def _goals(view, saved, proposed):
    constraints = saved['constraints'] if saved else {}
    pref = (saved or {}).get('selection', {}).get('basis', {}).get('preference', {})
    explicit = pref.get('explicit', bool(saved) or view['budget'] is not None)
    budget = constraints.get('budget', view['budget']) if explicit else None
    reserve = constraints.get('reserve', 0)
    prior = budget - reserve if budget is not None else None
    goal = pref.get('goal', 'budget' if explicit else 'savings')
    slow = pref.get('slow', False)
    if proposed is not None:
        check(saved and isinstance(proposed, dict) and proposed.keys() == {'budget','goal','slow'})
        budget, goal, slow = (proposed[k] for k in ('budget','goal','slow'))
        check(goal in ('budget','savings') and type(slow) is bool)
        check(budget is not None or goal == 'savings')
        validate(view, dict(budget=0 if budget is None else budget, reserve=reserve, ceiling=None, exclude=[]))
    return dict(budget=budget, reserve=reserve, goal=goal, slow=slow,
                changed=proposed is not None, originalTarget=prior)


def _measure(rec, invoice, old, row, terms, item, obs, later):
    """Reconcile the observed split against the approved independent contract."""
    from .follow import _micros
    delay = (date.fromisoformat(obs['started']) - date.fromisoformat(later['start'])).days
    t = dict(terms, days=later['coverage']['days'], activationDays=delay, rollout=obs['percent'])
    modeled = price(row, t, item['action'])
    if (not obs['termsConfirmed'] or modeled['routed'] != obs['switched']
            or modeled['skipped'] != obs['skipped'] or not (obs['switched'] + obs['skipped'])
            or 'setup' not in invoice):
        return 'Match the actual split, contract and explicit setup charge to this invoice.'
    if item['action'] == 'both' and not (obs['switched'] and obs['skipped']):
        return 'Confirm both parts of this combined change.'
    observed = settlement(row, t, item['action'], obs['switched'], obs['skipped'], obs['returns'])
    expected_service = item['after']
    service = _micros(row['amount'])
    effects = dict(adoption=modeled['after'] - expected_service,
                   retries=observed['after'] - modeled['after'],
                   unexplained=service - observed['after'],
                   setup=invoice['setup'] - item['fee'],
                   credits=invoice.get('credit', 0), adjustments=invoice.get('adjustment', 0))
    for value in effects.values():
        exact(value)
    rec['bridge'] = effects
    if effects['unexplained'] or modeled['before'] != old['amount']:
        return 'Reconcile the unexplained service difference before crediting the change.'
    if rec['quality']['status'] != 'pass':
        return 'Check service quality before counting a financial benefit.'
    rec['estimated'] = exact(modeled['before'] - service - invoice['setup'])
    rec['savingGap'] = exact(rec['expected'] - rec['estimated'])
    if modeled['fallbacks'] != obs['returns']:
        return 'The return rate differs from the model. Verify retry costs before expanding.'
    if delay or obs['percent'] != rec['plannedPercent']:
        return 'Confirm the start date and the achieved share before changing the plan.'
    if not obs['remainingCovered'] or obs['extraFee'] is None:
        return 'Confirm quality coverage, permission and added setup cost for the remaining calls.'
    return None


def _decision(rec, b, old, row, item, obs, ctx):
    saved, later, lines, terms, match, goals, now = ctx
    if not saved:
        return 'review', 'Open the saved decision to check what was implemented.'
    if not match or not obs or b['implementation'] != 'documented':
        if b['volumeAdjusted'] == b['service'] and b['service'] is not None and b['requests'] != old['requests']:
            return 'review', 'Demand alone explains the service charge. Confirm implementation before claiming savings.'
        if 'Different or missing approval receipt' in b['reasons']:
            return 'review', 'The receipt does not match. Choose the invoice for this saved decision.'
        return 'review', 'Add the implementation record and measured call counts for this decision.'
    if saved['policy'] != 'strict-v1' or not terms or row is None:
        return 'review', 'Supply the original independent terms and a matched approval under strict checks.'
    from .follow import SCOPE
    candidate = terms['evaluation']['candidate'] if item['routed'] else ''
    if (any(row[k] != old[k] for k in (*SCOPE,'attribution')) or row['attribution'] not in ('direct','mapped')
            or obs['action'] != item['action'] or obs['baseline'] != old['model']
            or obs['candidate'] != candidate or not later['start'] <= obs['started'] < later['end']
            or obs['eligible'] != row['eligible'] or not terms['independent']
            or (row['start'],row['end']) != (later['start'],later['end'])
            or obs['protectedTouched'] > (row['protected'] or 0)
            or obs['skipped'] > (row['duplicates'] or 0)
            or obs['switched'] + obs['skipped'] > (row['requests'] or 0)
            or (obs['lostTasks'] or 0) > obs['skipped']
            or (item['action']=='route' and (obs['skipped'] or not obs['switched']))
            or (item['action']=='clean' and (obs['switched'] or not obs['skipped']))
            or (item['action']=='both' and not (obs['switched'] and obs['skipped']))):
        return 'review', 'Match the owner, models, dates and eligible calls to the approved record.'
    if not goals['fictional'] and datetime.fromtimestamp(saved['at'], tz=timezone.utc).date().isoformat() > obs['started']:
        return 'review', 'The recorded start predates the approval. Check the implementation record.'
    rec.update(implementation='measured' if obs['active'] else 'ended',
               percent=obs['percent'], switched=obs['switched'], skipped=obs['skipped'],
               eligible=obs['eligible'], fallbacks=obs['returns'])
    q = assess(old, terms, obs, later['start'], later['end'], now[:10], goals['reused'])
    if (row['latency_ms'] or 0) > CEILING and q['status'] != 'critical':
        q = dict(q, status='fail', summary=f"Observed response time at the 95th percentile was {row['latency_ms']:,} ms, above {CEILING} ms.")
    rec['quality'] = q
    historical = (not saved['unchanged'] or saved['until'] <= datetime.fromisoformat(now.replace('Z','+00:00')).timestamp()
                  or 'Stale follow-up evidence' in b['reasons'] or not obs['active'])
    if q['status'] == 'critical' and not historical and (obs['switched'] or obs['skipped'] or obs['protectedTouched']):
        return 'rollback', 'Review restoring the last safe configuration with the owner before routing more work.'
    issue = None
    if b['variance'] is None or any(old[k] != row[k] for k in WORK):
        issue = 'Reconcile the invoice, workload and successful outcomes with the original period.'
    else:
        issue = _measure(rec, lines[row['id']], old, row, terms, item, obs, later)
        if rec['bridge']:
            check(sum(rec['bridge'].values()) == b['variance'])
    if historical:
        return 'review', 'Historical evidence only. Confirm the current rule and obtain a fresh decision.'
    if q['status'] != 'pass':
        return 'pause', 'Retest on fresh, representative work before moving more calls.'
    if issue:
        return 'pause', issue
    if goals['workspace'] is None or not goals['sameScope']:
        return 'pause', 'Reconcile every workspace charge before expanding.'
    if obs['percent'] > terms['rollout']:
        return 'pause', 'The measured share exceeds the approved limit. Check the rollout policy.'
    if rec['estimated'] is not None and rec['estimated'] < 0:
        return 'pause', 'This change cost more after setup. Review the overrun before committing more.'
    if not goals['single']:
        return 'review', 'Review all linked changes together before adjusting this plan.'
    budget = goals['budget']
    settings = dict(budget=budget or 0, reserve=goals['reserve'],
                    ceiling=saved['constraints']['ceiling'], exclude=[])
    preference = dict(goal=goals['goal'], slow=goals['slow'], explicit=budget is not None)
    future = forecast(row, terms, item['action'], obs['percent'], goals['other'],
                      settings, preference, obs['extraFee'])
    rec['future'] = future
    status = future['status']
    if status == 'loss':
        return 'pause', 'Continuing costs more than the previous approach. Recheck the contract.'
    if status == 'unreachable':
        return 'hold', 'No permitted increase meets this target. Review other workflows.'
    if status == 'expand':
        return 'expand', ('This is the smallest increase that meets your goal.' if goals['goal']=='budget'
                          else 'This share gives the largest additional reduction after new costs.')
    return 'hold', ('This share already meets your goal.' if goals['goal']=='budget'
                    else 'No permitted increase would reduce the next bill further.')


def _note(rec, invoice, bill, original_calls):
    from .ingest import display
    def amount(micros):
        return bill['currency'] + ' ' + display(micros * 10**6)
    actual = amount(invoice['actual']) if invoice['actual'] is not None else 'unavailable'
    verdict = {'pause':'Pause expansion', 'review':'Review evidence', 'rollback':'Review rollback',
               'expand':'Consider expansion', 'hold':'Hold steady'}[rec['verdict']]
    lines = [f"{verdict}. {rec['reason']}", rec['quality']['summary'],
             f"Period ending {bill['end']} UTC (exclusive). Expected {amount(invoice['planned'])}. Billed {actual}."]
    if invoice['requests'] is not None and original_calls is not None and invoice['requests'] != original_calls:
        lines.append(f"Requests changed from {original_calls:,} to {invoice['requests']:,}.")
        if invoice['volumeAdjusted'] is not None:
            lines.append(f"At original rates that volume costs {amount(invoice['volumeAdjusted'])}.")
    if rec['plannedPercent'] is not None:
        lines.append(f"Planned share {rec['plannedPercent']}%.")
    if rec['percent'] is not None:
        lines.append(f"Measured share {rec['percent']}%.")
    lines.append(f"Expected net saving {amount(rec['expected'])}.")
    if rec['estimated'] is not None:
        lines.append(f"Estimated reduction excluding credits and adjustments {amount(rec['estimated'])}.")
    if rec['verdict'] == 'expand':
        f = rec['future']
        lines.append(f"Review {rec['percent']}% to {f['percent']}% ({f['extra']:,} additional calls). "
                     f"Next bill at the same demand {amount(f['bill'])} versus {amount(f['current'])} if unchanged. "
                     + (f"Target after reserve {amount(f['target'])}. " if f['target'] is not None else "")
                     + f"Slower adoption at {f['slowPercent']}% costs {amount(f['slowBill'])}. "
                     f"Recheck service quality and setup before moving traffic. Stop if a protected call moves or quality falls.")
    return ('Fictional. ' if bill['simulated'] else '') + ' '.join(lines) + ' Savings remain unverified. No traffic changed through this review.'


def outcomes(view, plan, bill, later, lines, observations, receipt, saved, original, proposed, now):
    old = {r['id']: r for r in view['rows']}
    new = {r['id']: r for r in later['rows']}
    match = saved and saved['digest'] == receipt
    terms = original['terms'] if original else {}
    goals = _goals(view, saved, proposed)
    reused = overlaps(terms, observations)
    workspace = _total(later, lines)
    target = goals['originalTarget']
    same = old.keys() == new.keys() and all(
        all(r[k] == new[key][k] for k in ('provider','product','account','project','attribution','team','owner','model','workflow'))
        and (new[key]['start'],new[key]['end']) == (later['start'],later['end']) for key,r in old.items())
    if not same or any('Setup line missing' in b['reasons'] for b in bill['rows']):
        workspace = None
    if any('Different service window lengths' in b['reasons'] or
           'Different or missing approval receipt' in b['reasons'] for b in bill['rows']):
        target = None
    delta = exact(workspace-target) if target is not None and workspace is not None else None
    out = dict(**goals, receipt=bool(saved), version=saved['version'] if saved else None,
               workspace=workspace, workspaceVariance=delta, records=[])
    total_service = sum(l['service'] for l in lines.values())
    for b, item in zip(bill['rows'], plan['items'], strict=True):
        key = item['id']
        previous, row, t = old[key], new.get(key), terms.get(key)
        planned = (saved or {}).get('selection', view.get('selection', {})).get('percent')
        if planned is None and t:
            planned = t['rollout']
        actual = b['actual']
        rec = dict(plannedPercent=planned, percent=None, expected=item['net'], estimated=None,
                   observed=None if actual is None else exact(previous['amount']-actual),
                   serviceVariance=exact(b['service'] - item['after']) if b['variance'] is not None else None,
                   switched=None, skipped=None, eligible=previous['eligible'], protected=previous['protected'],
                   fallbacks=None, quality=result(), future=None, bridge=None, savingGap=None,
                   implementation=b['implementation'], unitBefore=_per(previous['amount'], previous['outcomes']),
                   unitAfter=_per(actual, b['outcomes']))
        ctx = (saved, later, lines, t, match, dict(goals, workspace=workspace, sameScope=same, fictional=bill['simulated'],
               reused=key in reused, single=len(plan['items']) == 1, other=total_service-(b['service'] or 0)), now)
        verdict, reason = _decision(rec, b, previous, row, item, observations.get(key), ctx)
        rec.update(verdict=verdict, reason=reason)
        rec['note'] = _note(rec, b, bill, previous['requests'])
        out['records'].append(rec)
    out['lead'] = min(range(len(out['records'])),
                      key=lambda i: PRIORITY.index(out['records'][i]['verdict']), default=None)
    return out
