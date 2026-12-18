"""Combine authorized daily rows before applying one contract to a complete pool."""
from calendar import monthrange
from decimal import Decimal
from fractions import Fraction
import re

from forecast import DAY, Plan, fmt, forecast_summary, iso_day, validate_days
from evidence.ingest import check
from workspace_api import daily_rows


def quantity(value):
    check(isinstance(value, (str, int, Decimal)) and
          re.fullmatch(r'(0|[1-9][0-9]{0,11})(\.[0-9]{1,12})?', str(value)))
    return Fraction(Decimal(str(value)))


def readable(n):
    return fmt(n, 12).rstrip('0').rstrip('.')


def recorded(pages, start, cutoff):
    """The recorded page envelope proves ordering independently of bucket dates."""
    check(isinstance(pages, list) and 1 <= len(pages) <= 64)
    stream = iter(pages)

    def read(cursor):
        page = next(stream, None)
        check(isinstance(page, dict) and set(page) == {'cursor','data','has_more','next_page'})
        check(page['cursor'] == cursor and isinstance(page['data'], list) and len(page['data']) <= 31)
        if not page['has_more']:
            check(page['next_page'] is None)
        for r in page['data']:
            check(isinstance(r, dict) and set(r) == {'user_id','start_time','end_time','totals'})
            check(isinstance(r['totals'], dict) and set(r['totals']) <= {'credits','cost_usd'})
        return page

    result = list(daily_rows(start, cutoff, read))
    check(next(stream, None) is None)
    return result


def credits(package, policy, budget=None):
    payload = package['payload']
    check(isinstance(payload, dict) and {'workspaces'} <= payload.keys() <= {'workspaces','plan'})
    through = iso_day(package['through'])
    start = through.replace(day=1)
    end = start.replace(day=monthrange(start.year, start.month)[1])
    cutoff = through + DAY
    scopes = set(policy['workspaces'])
    work = payload['workspaces']
    check(isinstance(work, list) and 0 < len(work) <= len(scopes))
    metrics, facts, rows = {}, [], []

    def add(key, label, value, unit, authority):
        text = readable(value)
        raw = text.replace(',', '')
        if unit == 'USD':
            text = '$' + fmt(value)
            raw = text[1:].replace(',', '')
        metrics[key] = dict(value=raw, unit=unit, authority=authority)
        rows.append(dict(label=label, value=text))

    def result(status, headline, caption, detail, action):
        return dict(status=status, headline=headline, caption=caption, detail=detail,
                    action=action, metrics=metrics, rows=rows, facts=facts)

    combined = [Fraction(0)] * through.day
    incomplete = set()
    for part in work:
        check(isinstance(part, dict) and part['workspace'] in scopes)
        scopes.remove(part['workspace'])
        if set(part) == {'workspace','pages'}:
            entries = recorded(part['pages'], start, cutoff)
        else:
            check(set(part) == {'workspace','days'} and isinstance(part['days'], list)
                  and len(part['days']) <= through.day)
            check(all(isinstance(r, dict) and set(r) == {'date','credits'} for r in part['days']))
            entries = [(iso_day(r['date']),r['credits']) for r in part['days']]
        for day, value in entries:
            check(start <= day < cutoff)
            quantity(value)
        check(len(set(d for d,_ in entries)) == len(entries))
        if len(entries) != through.day:
            incomplete.update(set(range(1,through.day+1)) - {day.day for day,_ in entries})
            continue
        values = validate_days(entries, start, cutoff)
        combined = [a+b for a,b in zip(combined,values)]
    if incomplete or scopes:
        facts.append(f'The review needs {through.day} completed UTC days from every approved source.')
        if incomplete:
            facts.append('Incomplete dates · ' + ', '.join(start.replace(day=i).isoformat() for i in sorted(incomplete)) + '.')
        facts.append('No missing day was counted as zero. No allowance or price was applied.')
        return result('partial','Missing usage','Forecast on hold',
                      'Some completed days or sources are missing. Missing usage is unknown.',
                      'Refresh the full period before estimating overage.')
    used = sum(combined)
    add('used', 'Credits used', used, 'credits', 'reported')
    facts.append(f'{through.day} complete UTC days through {through.isoformat()}.')
    partial = lambda why, action: result('partial', readable(used), 'credits used', why, action)
    if not policy['complete_pool'] or policy['metrics'] != 'full':
        return partial('Only the approved usage is shown. No shared allowance was applied.',
                       'Ask the contract owner for an authorized forecast.')
    plan = payload.get('plan')
    if plan is None:
        return partial('No allowance or price was supplied.', 'Add the contract for this billing cycle.')
    keys = {'cycle_start','cycle_end','included_credits','recent_days'}
    check(isinstance(plan, dict) and keys <= plan.keys() <= keys | {'overage_price_usd_per_credit'})
    check(iso_day(plan['cycle_start']) == start and iso_day(plan['cycle_end']) == end)
    allowance, window = quantity(plan['included_credits']), plan['recent_days']
    check(allowance > 0 and type(window) is int and 1 <= window <= 31)
    add('included','Included credits', allowance, 'credits', 'contract')
    if 'overage_price_usd_per_credit' not in plan:
        return partial('The overage rate is missing. No dollar estimate is available.',
                       'Check the price per extra credit in the contract.')
    price = quantity(plan['overage_price_usd_per_credit'])
    summary = forecast_summary(Plan(start, end, allowance, price, window), combined, cutoff)
    avg, low, recent, high = summary['cases']
    days = min(window,len(combined))
    add('pace',f'Last {days} days · per day', recent.pace, 'credits/day', 'observed mean')
    add('projected','Projected credits', recent.end_total,'credits','scenario')
    add('extra','Above allowance', max(0, recent.end_total-allowance), 'credits','scenario')
    add('rate','USD per extra credit', price, 'USD/credit','contract')
    add('overage','Estimated overage',recent.over_cost,'USD','scenario')
    facts.extend([f'One allowance applies to the approved pool. {summary["left_days"]} days remain.',
                  'Overage only. Excludes base fees and tax. Displayed dollar amounts round to cents.',
                  f'At the cycle average of {readable(avg.pace)} credits a day, overage would be ${fmt(avg.over_cost)}.',
                  f'Lower and higher recent paces give ${fmt(low.over_cost)} and ${fmt(high.over_cost)}. These are scenarios, not probabilities.'])
    context = (f'At {readable(recent.pace)} credits a day, this cycle would finish at '
               f'{readable(recent.end_total)} of {readable(allowance)} included credits.')
    if len(combined) >= 2 * window:
        previous = sum(combined[-2*window:-window]) / window
        if previous != recent.pace:
            verb = 'rose' if recent.pace > previous else 'fell'
            change = 'week' if window == 7 else f'{window} days'
            context = (f'Daily use {verb} from {readable(previous)} to {readable(recent.pace)} credits '
                       f'over the last {change}. The estimate assumes that pace continues.')
        facts.append(f'The previous {window} days averaged {readable(previous)} credits per day. '
                     'Daily totals cannot identify which workflow changed.')
    if budget is not None:
        diff = recent.over_cost - quantity(budget)
        add('difference','Overage less USD overage budget',diff,'USD','scenario')
        facts.append(f'Budget covers overage only. Compared with ${fmt(quantity(budget))}.')
    target = summary['daily_budget']
    if target is None:
        action = 'The cycle is closed. Check the final statement.'
    elif used > allowance:
        action = 'The allowance is exhausted. Review further usage against the contract.'
    else:
        add('target','Daily limit to stay included',target,'credits/day','scenario')
        action = f'Keep the remaining average at or below {readable(target)} credits a day to stay within the allowance.'
    return result('estimate', '$'+fmt(recent.over_cost), 'in estimated overage', context, action)
