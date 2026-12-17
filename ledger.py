"""Read vendor cost records, reconcile a complete local statement and retain unit boundaries."""
import json
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction

from forecast import DAY, amount, fmt, iso_day
from intelligence import label
from planner import decimal_rate


def day(value, unit=1):
    if isinstance(value, str) and 'T' in value:
        instant = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if instant.tzinfo is None:
            raise ValueError("Expected a timezone on cost buckets.")
        instant = instant.astimezone(timezone.utc)
        validate(not any((instant.hour, instant.minute, instant.second, instant.microsecond)))
        return instant.date()
    validate(str(value).isdigit())
    stamp = int(value)
    if unit == 1:
        validate(stamp % 86400 == 0)
    return datetime.fromtimestamp(stamp//unit, timezone.utc).date()


def display(value):
    # A nonzero sub-cent difference must never be rendered as a zero discrepancy.
    return fmt(value) if (value*100).denominator == 1 else decimal_rate(value)


def validate(condition):
    if not condition:
        raise ValueError("Check provider fields, currency, complete pagination and service period.")


def buckets(data, start, end, claude=False):
    validate(data['has_more'] is False and not data.get('next_page'))
    seen = set()
    for bucket in data['data']:
        a, b = ('starting_at', 'ending_at') if claude else ('start_time', 'end_time')
        first, last = day(bucket[a]), day(bucket[b])
        validate(start <= first <= end and last == first+DAY and first not in seen)
        seen.add(first)
        validate(isinstance(bucket['results'], list))
        yield from bucket['results']
    validate(len(seen) == (end-start).days+1)


def openai(data, start, end, currency):
    for result in buckets(data, start, end):
        charge = result['amount']
        validate(charge['currency'].upper() == currency)
        yield amount(charge['value'], 'OpenAI amount')


def anthropic(data, start, end, currency):
    for result in buckets(data, start, end, True):
        validate(result['currency'] == currency == 'USD')
        yield amount(result['amount'], 'Anthropic cents')/100


def gemini(data, start, end, currency):
    # Explicitly flattened daily Google Cloud cost projection, prefiltered to Gemini SKUs.
    seen = set()
    for row in data:
        key = (iso_day(row['date']), label(row['sku']))
        validate(key not in seen and start <= key[0] <= end and row['currency'] == currency)
        seen.add(key)
        yield amount(row['cost'], 'Gemini gross service cost')
    validate(len({entry[0] for entry in seen}) == (end-start).days+1)


def cursor(data, start, end, currency):
    validate(currency == 'USD' and data['totalUsageEventsCount'] == len(data['usageEvents'])
             and not data['pagination']['hasNextPage'] and data['pagination']['currentPage'] == 1)
    seen = set()
    for event in data['usageEvents']:
        validate(start <= day(event['timestamp'], 1000) <= end)
        key = json.dumps(event, sort_keys=True, default=str)
        validate(key not in seen and type(event['isChargeable']) is bool)
        seen.add(key)
        if event['isChargeable']:
            yield amount(event['chargedCents'], 'Cursor charged cents')/100


ADAPTERS = {'OpenAI API': (openai, 'Costs API · value'),
            'Anthropic': (anthropic, 'Legacy cost report · cents'),
            'Gemini': (gemini, 'Normalized Cloud SKU export · gross'),
            'Cursor': (cursor, 'Chargeable events · chargedCents')}


def key(row):
    provider, account = label(row['provider']), label(row['account'])
    start, end = iso_day(row['start']), iso_day(row['end'])
    currency, kind = label(row['currency']), label(row['type'])
    validate(start <= end and currency.isascii() and currency.isalpha() and currency.isupper() and len(currency) == 3)
    return provider, account, start, end, currency, kind


def reconcile(data):
    costs, bills, ids, duplicates, extras = {}, {}, {}, [], []
    for source in data['sources']:
        k = key(source)
        provider, account, start, end, currency, kind = k
        validate(kind == 'usage' and provider in ADAPTERS)
        for prior in costs:
            if prior[:2] == k[:2] and max(start, prior[2]) <= min(end, prior[3]):
                raise ValueError("Overlapping service periods for the same provider and account.")
        adapter, _ = ADAPTERS[provider]
        costs[k] = sum(adapter(source['data'], start, end, currency), Fraction())
    totals = {}
    for line in data['invoices']:
        k = key(line)
        provider, account, start, end, currency, kind = k
        identity = (provider, account, label(line['invoice']), label(line['line']))
        if identity in ids:
            if ids[identity] != line:
                raise ValueError('Conflicting invoice line identifiers.')
            duplicates.append(' / '.join(identity))
            continue
        ids[identity] = line
        charge = Decimal(str(line['amount']))
        validate(charge.is_finite() and kind in ('usage', 'tax', 'credit', 'adjustment', 'seat', 'commitment'))
        value = Fraction(charge)
        validate(kind == 'adjustment' or (value <= 0 if kind == 'credit' else value >= 0))
        totals[currency] = totals.get(currency, 0)+value
        if kind == 'usage':
            bills[k] = bills.get(k, 0)+value
        else:
            extras.append([provider, account, f'{start} – {end}', kind, currency, display(value)])
    rows, verified = [], []
    evidence = {}
    for entry in data.get('evidence', []):
        k = key(entry)
        validate(k in costs and k not in evidence)
        evidence[k] = entry
    for k in sorted(set(costs) | set(bills)):
        provider, account, start, end, currency, kind = k
        expected, billed = costs.get(k), bills.get(k)
        delta = billed-expected if None not in (expected, billed) else None
        status = ('Missing invoice' if billed is None else 'Unmatched charge' if expected is None
                  else 'Matched' if delta == 0 else 'Mismatch')
        rows.append([provider, account, f'{start} – {end}', currency, ADAPTERS[provider][1] if k in costs else '—',
                     display(expected) if expected is not None else '—', display(billed) if billed is not None else '—',
                     display(delta) if delta is not None else '—', status])
        ev = evidence.get(k)
        if delta == 0 and ev and ev.get('comparable') is True and ev.get('approved') is True:
            fields = [label(ev[x]) for x in ('baseline_reference', 'evidence_reference', 'reviewer', 'basis')]
            validate(fields[0] != fields[1])
            saving = amount(ev['baseline'], 'Comparable baseline') - billed
            if saving > 0:
                verified.append([provider, account, currency, display(saving), *fields])
    return dict(rows=rows, extras=extras, duplicates=duplicates, verified=verified,
                totals=[[code, display(total)] for code, total in sorted(totals.items())])


def read_ledger(path):
    if not path:
        return None
    try:
        return reconcile(json.loads(path.read_text(encoding='utf-8'), parse_float=Decimal))
    except (ArithmeticError, KeyError, AttributeError, TypeError, OverflowError) as err:
        raise ValueError("Check the ledger structure, timestamps and decimal amounts.") from err
