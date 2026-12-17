"""Offline, fail-closed projections of two provider analytics formats.

Each reader consumes previously redacted daily usage and cost pages sharing the
same dimensions. No calls, API keys, response headers or content fields.
"""
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from .ingest import HEADER, check, code, count, day, display, header, money, normalize


def shape(obj, required, optional=()):
    check(isinstance(obj, dict) and set(required) <= obj.keys() <= set(required) | set(optional),
          'Unexpected response fields. Check the documented metadata projection.')


def bucket(start, end, unix):
    if unix:
        count(start)
        count(end)
        check(start % 86400 == 0 and end == start + 86400)
        check(end <= 253402214400)
        return datetime.fromtimestamp(start, timezone.utc).date().isoformat()
    for stamp in (start, end):
        check(isinstance(stamp, str) and stamp.endswith('T00:00:00Z'))
        day(stamp[:-10])
    check((date.fromisoformat(end[:10])-date.fromisoformat(start[:10])).days == 1)
    return start[:10]


def decimal_text(value):
    if isinstance(value, Decimal):
        check(value.is_finite() and -12 <= value.as_tuple().exponent <= 14)
        return format(value, 'f')
    check(type(value) in (int, str))
    return str(value)


def openai(page, kind):
    """Daily project_id grouping only, no attribution to a key owner."""
    seen = set()
    for item in page:
        shape(item, ['start_time', 'end_time', 'results'], ['object'])
        first = bucket(item['start_time'], item['end_time'], True)
        check(first not in seen and isinstance(item['results'], list) and item['results'])
        seen.add(first)
        for row in item['results']:
            required = (['amount'] if kind == 'cost' else
                        ['input_tokens', 'output_tokens', 'num_model_requests'])
            optional = [] if kind == 'cost' else ['input_cached_tokens', 'input_uncached_tokens']
            nullable = ['model', 'user_id', 'api_key_id']
            shape(row, ['project_id', *required], ['object', *optional, *nullable])
            check(all(row.get(k) is None for k in nullable), 'Expected project-only dimensions.')
            project = row['project_id']
            if project is not None:
                code(project)
            if kind == 'cost':
                amt = row['amount']
                shape(amt, ['value', 'currency'])
                check(amt['currency'] in ('usd', 'USD'))
                fields = dict(amount=display(money(decimal_text(amt['value']))))
            else:
                inputs = count(row['input_tokens'])
                cached, uncached = row.get('input_cached_tokens'), row.get('input_uncached_tokens')
                check(sum(count(q) for q in (cached, uncached) if q is not None) <= inputs)
                fields = dict(requests=count(row['num_model_requests']), unit='tokens',
                              units=inputs+count(row['output_tokens']), cached=cached,
                              uncached=uncached)
            yield (first, project, None), fields


def claude(page, kind, enterprise):
    """Current analytics endpoint shape, excluding legacy cost_report responses."""
    project_key = 'claude_project_id' if enterprise else 'workspace_id'
    for item in page:
        shape(item, ['starting_at', 'ending_at', 'group', kind])
        first = bucket(item['starting_at'], item['ending_at'], False)
        group, metrics = item['group'], item[kind]
        shape(group, ['model', project_key])
        project, model = group[project_key], group['model']
        if project is not None:
            code(project)
        if model is not None:
            code(model, True)
        if kind == 'cost':
            shape(metrics, ['amount', 'currency'], ['list_amount', 'requests'])
            check(metrics['currency'] == 'USD')
            # Analytics cost.amount is post-discount fractional cents, not dollars.
            cents = money(metrics['amount'])
            check(cents % 100 == 0, 'Cannot represent this fractional cent value exactly.')
            fields = dict(amount=display(cents // 100))
            if metrics.get('list_amount') is not None:
                money(metrics['list_amount'])
            if metrics.get('requests') is not None:
                fields['requests'] = count(metrics['requests'])
        else:
            shape(metrics, ['total_tokens', 'requests'],
                  ['uncached_input_tokens', 'cache_read_input_tokens', 'output_tokens'])
            check(sum(count(metrics[k]) for k in ('cache_read_input_tokens',
                      'uncached_input_tokens', 'output_tokens') if k in metrics)
                  <= count(metrics['total_tokens']), 'Token components exceed total.')
            fields = dict(requests=count(metrics['requests']), unit='tokens',
                          units=count(metrics['total_tokens']),
                          cached=metrics.get('cache_read_input_tokens'),
                          uncached=metrics.get('uncached_input_tokens'))
        yield (first, project, model), fields


def convert(data):
    """Return a spend-1 document that the same operator can import or review."""
    meta = header(data)
    shape(data, HEADER | {'product', 'account', 'usage', 'cost'}, ['statement', 'mappings'])
    product = data['product']
    check(meta['currency'] == 'USD' and product in ('API', 'Claude Enterprise', 'Claude Console'))
    account = code(data['account'])
    provider = 'OpenAI' if product == 'API' else 'Anthropic'
    duration = (date.fromisoformat(meta['end']) - date.fromisoformat(meta['start'])).days
    data_sets = {}
    for kind in ('usage', 'cost'):
        raw = data[kind]
        shape(raw, ['data', 'has_more'], ['next_page', 'object', 'data_refreshed_at'])
        check(raw['has_more'] is False and raw.get('next_page') is None and
              isinstance(raw['data'], list), 'Expected a complete, terminal page.')
        page = raw['data']
        rows = openai(page, kind) if product == 'API' else claude(page, kind, product == 'Claude Enterprise')
        by_scope = {}
        for scope, fields in rows:
            check(meta['start'] <= scope[0] < meta['end'])
            check(scope not in by_scope, 'Duplicate day and dimensions.')
            by_scope[scope] = fields
        check(len({s[0] for s in by_scope}) == duration, 'Missing daily evidence.')
        data_sets[kind] = by_scope

    costs, usage = data_sets['cost'], data_sets['usage']
    check(usage.keys() <= costs.keys(), 'Unpriced usage or mismatched provider groupings.')
    rows = []
    for key, charged in costs.items():
        first, project, model = key
        end = (date.fromisoformat(first) + timedelta(days=1)).isoformat()
        observed = usage.get(key, {})
        if 'requests' in charged and observed:
            check(charged['requests'] == observed['requests'], 'Inconsistent request counts.')
        natural_id = json.dumps([provider, account, product, key], separators=(',', ':'))
        rows.append(dict(id='e'+hashlib.sha256(natural_id.encode()).hexdigest()[:32],
                         account=account, provider=provider, product=product,
                         project=project, model=model, start=first, end=end,
                         **dict(charged, **observed)))
    document = dict(meta, rows=rows, mappings=data.get('mappings', []), statement=data.get('statement'))
    normalize(document)
    return document
