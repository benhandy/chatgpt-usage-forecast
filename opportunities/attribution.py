"""Attach period evidence without adding it to charges or inferring posting dates."""
import csv
import io
import json
from collections import Counter
from datetime import date, timedelta

from evidence.ingest import check, code, day, display
from lab.protocol import digest

HEADER = ('workspace', 'source', 'revision', 'start', 'end_exclusive', 'currency',
          'provider', 'product', 'account', 'workflow', 'model', 'amount')


def reporting(raw):
    """Only an aggregate, reporting-only grain. No synthetic owner, tests or price."""
    reader = csv.reader(io.StringIO(raw, newline=''), strict=True)
    try:
        check(tuple(next(reader, [])) == HEADER, 'Keep the workflow template headings in order.')
        rows, seen, meta = [], set(), None
        for line, values in enumerate(reader, 2):
            check(len(rows) < 100000, 'Use at most 100,000 rows.')
            check(len(values) == len(HEADER), f'Row {line} needs all twelve columns.')
            space, source, rev, start, end, currency, *grain, amount = values
            check(rev.isascii() and rev.isdigit() and 0 < len(rev) <= 16,
                  f'Row {line} needs a positive revision number.')
            head = dict(workspace=space, source=source, revision=int(rev), currency=currency,
                        start=start, end=end, recorded=end+'T00:00:00Z', schema='spend-1')
            check(meta is None or meta == head, f'Row {line} changes the source, revision, period or currency.')
            meta = head
            key = tuple(grain)
            check(key not in seen, f'Row {line} repeats an account, product, workflow and model. Combine charges first.')
            seen.add(key)
            row = dict(zip(HEADER[6:11], grain))
            for k in ('workflow', 'model'):
                row[k] = row[k] or None
            rows.append(dict(row, id=digest(key), amount=amount))
    except csv.Error:
        raise ValueError('Check the quoting and delimiters in the workflow CSV.') from None
    check(rows, 'Include at least one workflow row.')
    return json.dumps(dict(meta, rows=rows), separators=(',', ':'))


def charges(view, bill):
    from .service import micros
    check(bill.keys() == {'start','end','currency','total','providers','budget'})
    check(bill['currency'] == view['currency'], 'Use the same currency in both files.')
    end = date.fromisoformat(day(bill['end'])) + timedelta(days=1)
    check((view['start'], view['end']) == (bill['start'], end.isoformat()),
          'Match the charge dates. The detail end is the day after the last charge date.')
    expected = {code(p['name'], True): micros(p['amount']) for p in bill['providers']}
    check(len(expected) == len(bill['providers']) and sum(expected.values()) == micros(bill['total']),
          'Check provider aliases and totals on the bill.')
    actual = Counter()
    for row in view['rows']:
        actual[row['provider']] += row['amount']
    check(actual.keys() <= expected.keys(), 'A provider alias differs from the bill. Match names exactly.')
    check(all(actual[k] <= v for k, v in expected.items()), 'A provider subtotal exceeds the bill. Check scope and duplicates.')
    return {k: v-actual[k] for k, v in expected.items() if v > actual[k]}


def compare(now, prior):
    check(all(now[k] == prior[k] for k in ('source','workspace','currency')),
          'Choose the same workspace, source and currency.')
    check(prior['end'] <= now['start'] and prior['coverage']['days'] == now['coverage']['days'],
          'Choose an earlier, non-overlapping period of the same length.')
    check(prior['revision'] <= now['revision'] and prior['recorded'] <= now['recorded'],
          'Check the revision and recording order.')
    for v in (now, prior):
        check(v['coverage']['days'] == v['coverage']['represented'], 'The detailed period has gaps.')
        check(v['totals']['statement_delta'] in (None, '0'), 'Resolve the statement difference before comparing.')
    def accounts(v):
        return {(r['provider'], r['product'], r['account']) for r in v['rows']}
    check(accounts(now) == accounts(prior), 'Account or product coverage changed. Compare like-for-like exports.')

    def key(r, v):
        return (r['id'], r['scope'], r['attribution'], r['team'],
                (date.fromisoformat(r['start']) - date.fromisoformat(v['start'])).days,
                (date.fromisoformat(r['end']) - date.fromisoformat(v['end'])).days)
    old = {key(r, prior): r for r in prior['rows']}
    matched, added = {}, 0
    for r in now['rows']:
        before = old.pop(key(r, now), None)
        if before is None:
            added += r['amount']
            continue
        part = dict(delta=r['amount']-before['amount'])
        if r['unit'] and r['unit'] == before['unit'] and before['units'] and r['units']:
            # Previous blended rate. Retain sub-micro rounding in rate.
            num = (r['units'] - before['units']) * before['amount']
            volume = (1 if num >= 0 else -1) * (abs(num) // before['units'])
            rate = part['delta'] - volume
            if max(abs(volume), abs(rate)) < 2**53:
                part.update(volume=volume, rate=rate, units=before['units'])
        matched[r['id']] = part
    removed = sum(r['amount'] for r in old.values())
    delta = now['amount'] - prior['amount']
    check(sum(p['delta'] for p in matched.values()) + added - removed == delta)
    return dict(start=prior['start'], end=prior['end'], total=prior['amount'], delta=delta,
                unmatched=len(old)+len(now['rows'])-len(matched), added=added, removed=removed,
                matches=matched, statements=all(v['totals']['statement_delta']=='0' for v in (prior,now)))


def link(uploads, request):
    """Prior evidence is read-only. Only the current source can reach a quote."""
    from .service import snapshot, utc, decode, micros
    fields = {'op','upload','current','bill'}
    check(fields <= request.keys() <= fields | {'replaces'})
    today = utc().date().isoformat()
    raw = uploads.read(request['upload'])
    view = snapshot(raw, today, False)
    bill = request['bill']
    gap = charges(view, bill) if bill else {}
    check(view['totals']['statement_delta'] in (None, '0'), 'Resolve the statement difference first.')
    if request['current']:
        check(not gap, 'The earlier detail must cover every provider subtotal.')
        current = snapshot(uploads.read(request['current']), today, False)
        return compare(current, view)
    previous = None
    if 'replaces' in request:
        key = request['replaces']
        check(key in uploads.active and key != request['upload'])
        previous = snapshot(uploads.read(key), today, False)
        check(view['revision'] > previous['revision'] and view['recorded'] >= previous['recorded'],
              'Supply a newer revision. Use Data for a different analysis.')
        check(all(view[k] == previous[k] for k in ('workspace','source','start','end','currency')),
              'Use the same workspace, source, dates and currency.')
        def accounts(v):
            result = Counter()
            for r in v['rows']:
                result[(r['provider'], r['product'], r['account'])] += r['amount']
            return dict(result)
        check(accounts(view) == accounts(previous), 'Account amounts changed. Open a new analysis in Data.')
    check(bill is not None or previous)
    data = decode(raw)
    response = dict(workspace=view['workspace'], source=view['source'], accounts=len({
        (r['provider'],r['product'],r['account']) for r in view['rows']}),
        remainder=sum(gap.values()), budget=view['budget'])
    if gap:
        check(not data['terms'] and view['totals']['statement_delta'] is None,
              'Partial details must be reporting only. Supply the complete statement and contracts.')
        for provider, amount in gap.items():
            data['evidence']['rows'].append(dict(id=digest(['remainder',provider]), provider=provider,
                account='unmatched', product='Unmatched charges', amount=display(amount*10**6)))
    if previous:
        def records(v):
            return {r['id']: tuple(r.get(k) for k in ('scope','start','end','amount','team','attribution','unit','units'))
                    for r in v['rows']}
        response['identical'] = (records(view) == records(previous) and
            view['totals']['statement_delta'] == previous['totals']['statement_delta'])
        if previous['budget'] is not None:
            data['budget'] = response['budget'] = previous['budget']
    if bill and bill['budget'] is not None:
        data['budget'] = response['budget'] = micros(bill['budget'])
    if gap or data['budget'] != view['budget']:
        new = uploads.preflight(json.dumps(data, separators=(',',':')))
        response['upload'] = new['upload']
    return response
