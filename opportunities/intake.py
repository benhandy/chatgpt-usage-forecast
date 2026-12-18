"""Stateless, closed-period Workspace summaries. No contracts or prices inferred."""
import csv
from io import StringIO
from itertools import pairwise
import re

import forecast
from evidence.ingest import SCALE, code, display, money
from operations import utc
from . import drivers

MAX_BYTES = 16_000_000
MAX_ROWS = 100_000
MAX_PROVIDERS = 100
FIELDS = ('date', 'provider', 'amount', 'currency')
ALIASES = {
    'date': 'date', 'charge date': 'date', 'service date': 'date',
    'provider': 'provider', 'provider name': 'provider', 'vendor': 'provider',
    'amount': 'amount', 'charge': 'amount', 'cost': 'amount',
    'currency': 'currency', 'currency code': 'currency',
}
FORMAT = 'Include only date, provider, amount and currency, or use date and credits for daily usage.'
ROWS = 'Include a header and 1 to 100,000 data rows.'
CSV = 'Use a comma-separated CSV with one record per line. Check quotes and remove blank rows.'
PROVIDERS = 'Use up to 100 distinct provider aliases.'
ENCODING = 'Save the CSV as UTF-8 text and try again.'


class Invalid(ValueError):
    """Only fixed, field-safe guidance can cross the request boundary."""


def require(condition, hint):
    if not condition:
        raise Invalid(hint)


def closed(value, today):
    try:
        day = forecast.iso_day(value)
    except ValueError:
        raise Invalid('Enter a valid date in YYYY-MM-DD format.') from None
    require(day < today, 'Use only completed days. Today and future dates in UTC are still open.')
    return day


def decimal(value, field):
    try:
        return money(value)
    except ValueError:
        raise Invalid(f'{field} must be a nonnegative decimal with up to 15 whole digits and '
                      '12 decimal places. Remove symbols, commas and leading zeros.') from None


def currency(value):
    require(isinstance(value, str) and re.fullmatch('[A-Z]{3}', value),
            'Use one three-letter uppercase currency code throughout.')
    return value


def provider(value):
    try:
        alias = code(value, label=True)
    except ValueError:
        raise Invalid('Use a short provider alias starting with a letter or digit. '
                      'Remove personal details, email addresses and keys.') from None
    require('  ' not in alias, 'Use a single space between words in the provider alias.')
    return alias


def comparison(total, budget):
    return dict(budget=None if budget is None else display(budget),
                difference=None if budget is None else display(total - budget))


def summary(kind, start, end, count, days, unit, total, budget, providers):
    remainder = total - sum(providers.values())
    require(remainder >= 0, 'The provider breakdown exceeds the total. Check the amounts.')
    ranked = sorted(providers.items(), key=lambda item: (-item[1], item[0]))
    return dict(kind=kind, start=start.isoformat(), end=end.isoformat(), days=days, count=count,
                currency=unit, total=display(total), unallocated=display(remainder),
                **comparison(total, budget),
                providers=[dict(name=name, amount=display(value)) for name, value in ranked])


def manual(data, today, budget):
    required = {'kind', 'start', 'end', 'currency', 'total'}
    require(required <= data.keys() <= required | {'budget', 'providers'},
            'Enter the period, currency and total. Only budget and provider breakdown are optional.')
    start, end = closed(data['start'], today), closed(data['end'], today)
    require(start <= end, 'The end date must be on or after the start date.')
    unit, total = currency(data['currency']), decimal(data['total'], 'Total')
    rows = data.get('providers', [])
    require(isinstance(rows, list) and len(rows) <= MAX_PROVIDERS, PROVIDERS)
    providers, seen = {}, set()
    for row in rows:
        require(isinstance(row, dict) and row.keys() == {'name', 'amount'},
                'Include only the provider alias and its amount in each breakdown row.')
        name = provider(row['name'])
        require(name.casefold() not in seen, 'Duplicate provider. Use one total per provider.')
        seen.add(name.casefold())
        providers[name] = decimal(row['amount'], 'Provider amount')
    return summary('manual', start, end, 1, (end - start).days + 1, unit, total, budget, providers)


def lines(raw):
    require(isinstance(raw, str), ENCODING)
    require(len(raw) <= MAX_BYTES and len(raw.encode('utf-8')) <= MAX_BYTES,
            'Use a CSV of at most 16,000,000 bytes.')
    require('\x00' not in raw and '\ufffd' not in raw, ENCODING)
    for line in StringIO(raw.removeprefix('\ufeff'), newline=''):
        # Bound delimiter-heavy records before csv.reader can allocate all the fields.
        require(len(line) <= 512, 'Shorten long rows. Include only the required columns.')
        yield line


def records(reader, width):
    for number, row in enumerate(reader, 1):
        require(number <= MAX_ROWS, ROWS)
        require(reader.line_num == number + 1 and len(row) == width,
                f'Row {number} (line {number + 1} including the header). Each row needs the same columns as the header. {CSV}')
        yield row


def header(label):
    try:
        value = code(label.strip(' '), label=True)
    except ValueError:
        raise Invalid('Use short, distinct column headings without personal details or symbols.') from None
    # A headerless file must never silently lose its first dated charge.
    require(value[0].isalpha(), 'Add a header row above the records. ' + FORMAT)
    return re.sub(r'[ _-]+', ' ', value.lower())


def mapping(labels, data):
    require(len(labels) == 4, FORMAT)
    require(len(set(labels)) == 4, 'Duplicate column. Use a distinct heading for each field.')
    known = {}
    for index, label in enumerate(labels):
        field = ALIASES.get(label)
        if field:
            require(field not in known, 'Ambiguous columns. Keep one heading for each field.')
            known[field] = str(index)
        else:
            # Block common non-charge headings even with an explicit override.
            compact = re.sub('[ .]', '', label)
            require(not re.search(r'credit|token|unit|request|usage|cent|micro|price|rate|budget|'
                                  r'prompt|message|content|employee|email|user|person|account|'
                                  r'fullname|firstname|lastname|contact|phone|owner|chat|input|output|'
                                  r'password|secret|key|auth|credential|model|quantity', compact), FORMAT)
    if 'mapping' not in data:
        if len(known) < 4:
            return dict(columns=['Column A', 'Column B', 'Column C', 'Column D'],
                        mapping={field: known.get(field, '') for field in FIELDS},
                        hint='Check your spreadsheet and match each field to its column letter.')
        return known
    chosen = data['mapping']
    require(isinstance(chosen, dict) and chosen.keys() == set(FIELDS)
            and all(isinstance(i, str) for i in chosen.values())
            and set(chosen.values()) == {'0', '1', '2', '3'} and known.items() <= chosen.items(),
            'Match each column once and keep recognized headings in place.')
    return chosen


def credits(labels, rows, today, details):
    samples = []
    for number, row in enumerate(rows, 1):
        day, value = row if labels[0] == 'date' else reversed(row)
        try:
            decimal(value, 'Daily credits')  # Bound size before the engine parses a Fraction.
            samples.append((closed(day, today), value))
        except Invalid as error:
            raise Invalid(f'Row {number} (line {number + 1} including the header). {error}') from None
    require(samples, ROWS)
    start, end = min(samples)[0], max(samples)[0]
    try:
        values = forecast.validate_days(samples, start, end + forecast.DAY)
    except ValueError:
        raise Invalid('Include exactly one daily credit total for every UTC day. '
                      'Check for missing or duplicate dates and enter zero only if verified.') from None
    scaled = sum(values) * SCALE
    require(scaled.denominator == 1, 'Use at most 12 decimal places for daily credits.')
    result = dict(kind='credits', start=start.isoformat(), end=end.isoformat(),
                  count=len(values), days=len(values), total=display(scaled.numerator))
    if details:
        peak = max(values)
        result['peak'] = dict(date=(start + forecast.DAY * values.index(peak)).isoformat(),
                              amount=display((peak * SCALE).numerator), count=values.count(peak))
    return result


def charges(columns, rows, today, budget, details):
    indices = [int(columns[field]) for field in FIELDS]
    dates, seen, providers, aliases = set(), set(), {}, {}
    unit = None
    for number, row in enumerate(rows, 1):
        date, alias, value, curr = (row[i] for i in indices)
        try:
            day, name, amount = closed(date, today), provider(alias), decimal(value, 'Amount')
            require(currency(curr) == unit or unit is None, 'Split different currencies into separate files.')
            unit = curr
            require(aliases.setdefault(name.casefold(), name) == name,
                    'Use consistent capitalization for each provider alias.')
            require(len(aliases) <= MAX_PROVIDERS, PROVIDERS)
            key = (day, name, amount)
            require(key not in seen, 'Duplicate charge. Verify identical rows or combine confirmed charges.')
        except Invalid as error:
            raise Invalid(f'Row {number} (line {number + 1} including the header). {error}') from None
        seen.add(key)
        dates.add(day)
        providers[name] = providers.get(name, 0) + amount
    require(seen, ROWS)
    first, last = min(dates), max(dates)
    result = summary('charges', first, last, len(seen), len(dates),
                     unit, sum(providers.values()), budget, providers)
    if details:
        drivers.enrich(result, providers, seen)
    if (last - first).days + 1 > len(dates):
        # Only gaps between supplied dates are knowable. Bound the response
        # without enumerating every day in a potentially very long period.
        ranges = []
        count = 0
        for left, right in pairwise(sorted(dates)):
            if right - left > forecast.DAY:
                count += 1
                if len(ranges) < 3:
                    ranges.append([(left + forecast.DAY).isoformat(), (right - forecast.DAY).isoformat()])
        result['gaps'] = dict(count=count, ranges=ranges)
    return result


MAX_CHARGE = 10**15 * SCALE - 1
EVIDENCE = 'Reopen the original charge CSV to check the dates and provider totals.'


def aggregate(value):
    try:
        return money(value, aggregate=True)
    except ValueError:
        raise Invalid(EVIDENCE) from None


def window(data, today):
    """Check a bounded summary, never an approval, source attestation or bill."""
    require(isinstance(data, dict) and data.keys() ==
            {'start', 'end', 'days', 'currency', 'total', 'providers'}, EVIDENCE)
    start, end = closed(data['start'], today), closed(data['end'], today)
    days = data['days']
    require(type(days) is int and 0 < days <= MAX_ROWS and (end - start).days + 1 == days,
            'Check missing dates. Each period needs charges recorded on every day.')
    rows = data['providers']
    require(isinstance(rows, list) and 1 <= len(rows) <= MAX_PROVIDERS, EVIDENCE)
    ledger, aliases, represented = {}, set(), set()
    count = omitted = 0
    for row in rows:
        require(isinstance(row, dict) and row.keys() ==
                {'name', 'amount', 'entries', 'omitted', 'rest'}, EVIDENCE)
        name = provider(row['name'])
        require(name.casefold() not in aliases, EVIDENCE)
        aliases.add(name.casefold())
        amount, rest = aggregate(row['amount']), aggregate(row['rest'])
        entries, tail = row['entries'], row['omitted']
        require(isinstance(entries, list) and 1 <= len(entries) <= drivers.DAY_LIMIT
                and type(tail) is int and 0 <= tail <= days - len(entries)
                and (tail == 0 or len(entries) == drivers.DAY_LIMIT), EVIDENCE)
        offsets = {}
        for item in entries:
            require(isinstance(item, dict) and item.keys() == {'date', 'amount', 'count'}, EVIDENCE)
            offset = (closed(item['date'], today) - start).days
            require(0 <= offset < days and offset not in offsets
                    and type(item['count']) is int and 1 <= item['count'] <= MAX_ROWS, EVIDENCE)
            # Identical charges for this provider and day were rejected on import.
            # The lowest possible n distinct values are 0, 1, ... n-1 trillionths.
            n = item['count']
            amount_today = aggregate(item['amount'])
            spread = n * (n - 1) // 2
            require(spread <= amount_today <= n * MAX_CHARGE - spread, EVIDENCE)
            count += n
            offsets[offset] = (item['date'], amount_today)
        represented.update(offsets)
        count += max(tail, (rest + MAX_CHARGE - 1) // MAX_CHARGE)
        omitted += tail
        values = [value for _, value in offsets.values()]
        require(rest <= min(values) * tail and sum(values) + rest == amount, EVIDENCE)
        ledger[name] = (amount, offsets)
    require(count <= MAX_ROWS and len(represented) + omitted >= days and
            sum(value for value, _ in ledger.values()) == aggregate(data['total']), EVIDENCE)
    return start, end, currency(data['currency']), ledger


def period(data, today):
    require(set(data) == {'kind', 'current', 'earlier', 'sameScope'} and data['sameScope'] is True,
            'Check that both files cover the same billing scope and use consistent aliases.')
    start, end, unit, current = window(data['current'], today)
    before, stop, other, earlier = window(data['earlier'], today)
    require(unit == other, 'Choose an earlier file in the same currency. No exchange rates are applied.')
    require(stop < start, 'Choose an earlier period ending before the current one. Dates cannot overlap.')
    require(end - start == stop - before, 'Choose an earlier file with the same number of calendar days.')
    return drivers.explain(current, earlier, start, before)


def analyze(data):
    """Return one summary, safe column choices, or a fixed correction hint. Retain nothing."""
    try:
        require(isinstance(data, dict), FORMAT)
        today = utc().date()
        if data.get('kind') == 'period':
            return period(data, today)
        budget = None if data.get('budget', '') == '' else decimal(data['budget'], 'Budget')
        if data.get('kind') == 'compare':
            # Stateless arithmetic only. A comparison cannot open or amend evidence.
            require(data.keys() == {'kind', 'total', 'budget'}, FORMAT)
            try:
                total = money(data['total'], aggregate=True)
            except ValueError:
                raise Invalid('Check the recorded total and try again.') from None
            return comparison(total, budget)
        if data.get('kind') == 'manual':
            return manual(data, today, budget)
        details = data.get('details', False)
        require(data.get('kind') == 'csv' and {'kind', 'raw'} <= data.keys()
                <= {'kind', 'raw', 'budget', 'mapping', 'details'} and type(details) is bool, FORMAT)
        reader = csv.reader(lines(data['raw']), strict=True)
        fields = next(reader, [])
        require(reader.line_num == 1 and fields, ROWS)
        labels = [header(label) for label in fields]
        rows = records(reader, len(labels))
        if sorted(labels) == ['credits', 'date']:
            require(budget is None and 'mapping' not in data,
                    'Daily credits use only date and credits. Remove the budget and column mapping.')
            return credits(labels, rows, today, details)
        columns = mapping(labels, data)
        if 'columns' in columns:
            require(sum(1 for row in rows) > 0, ROWS)
            return columns
        return charges(columns, rows, today, budget, details)
    except Invalid as error:
        return {'hint': str(error)}
    except UnicodeError:
        return {'hint': ENCODING}
    except csv.Error:
        return {'hint': CSV}
