"""Generate an independent invoice fixture and compare using the existing statement ledger."""
from datetime import datetime, timezone
from ledger import reconcile
from .fixtures import records
from .analysis import check


def invoice(source, variant='Standard'):
    check(variant in ('Standard', 'Exceptions', 'Conflict'))
    data = dict(sources=[], invoices=[])
    rows = list(records(source))
    for vendor, bill in [('OpenAI API', '7440'), ('Gemini', '4710')]:
        meta = dict(provider=vendor, account='Northstar', start='2025-06-01', end='2025-06-30',
                    currency='USD', type='usage')
        buckets = []
        for day in range(1, 31):
            stamp = f'2025-06-{day:02}'
            subset = [r for r in rows if r['date'] == stamp and r['provider'] == vendor]
            check(len(subset) == (4 if vendor == 'OpenAI API' else 3), 'Incomplete service records.')
            dollars, cents = divmod(sum(r['amount'] for r in subset), 100)
            value = f'{dollars}.{cents:02}'
            if vendor == 'Gemini':
                buckets.append(dict(date=stamp, sku='Northstar usage', currency='USD', cost=value))
            else:
                start = int(datetime(2025, 6, day, tzinfo=timezone.utc).timestamp())
                buckets.append(dict(start_time=start, end_time=start+86400,
                                    results=[dict(amount=dict(value=value, currency='usd'))]))
        payload = buckets if vendor == 'Gemini' else dict(data=buckets, has_more=False)
        data['sources'].append(dict(meta, data=payload))
        data['invoices'].append(dict(meta, invoice='NS-06', line='1', amount=bill))
    lines = data['invoices']
    lines.append(dict(lines[0], type='credit', amount='-30', line='2'))
    if variant != 'Standard':
        lines.extend([dict(lines[0], account='Unknown', line='3', amount='8'), lines[0].copy()])
    if variant == 'Conflict':
        lines.append(dict(lines[0], amount='1'))
    return reconcile(data)
