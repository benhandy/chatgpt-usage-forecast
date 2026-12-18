"""Fictional post-repair exports. No application source, examples or scores."""
import csv
import importlib.util
import io
import json
from decimal import Decimal
from pathlib import Path

import ledger
from workbook import workbook

# Private instance of the unmodified prior ledger. The prior corpus keeps its own seed.
SEED = '00620a63eadf1f0b0a9dda348240fb1719efadfbf00e555f'
_spec = importlib.util.spec_from_file_location('second_ledger', Path(ledger.__file__))
_bank = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_bank)
_bank.SEED = SEED
_bank.STYLES['reseal'] = ('Bracken', 'Cinder', 'Flint', 'Gossamer', 'Marl',
                          'Osprey', 'Spruce', 'Topaz')

# Design, transport, base economic roles and structural features.
# Each consecutive dozen follows ledger.FAMILIES. IDs, orgs, dates and cosmetic
# changes never establish uniqueness. Every design has a distinct field set.
DESIGNS = {
    60: ('Work orders', 'csv', 'invoice org project work id date desc role currency amount', ''),
    61: ('Voucher register', 'xlsx', 'org invoice voucher gl project date posting id role amount currency', ''),
    62: ('Dealer sales', 'tsv', 'partner org invoice project sku provider id date role currency amount', 'metadata'),
    63: ('Instance hours', 'jsonl', 'invoice org region resource meter units id project date role amount currency', 'clock'),
    64: ('Batch inference', 'csv', 'org invoice date project id batch model tokens requests role currency amount', 'bom'),
    65: ('Seat assignments', 'xlsx', 'date org project invoice id tier seats sku role amount currency', 'register'),
    66: ('Drawdown journal', 'tsv', 'invoice id org project wallet date desc units role currency amount', 'utf16 pages'),
    67: ('Capacity agreement', 'csv', 'org contract invoice date id project plan desc role amount currency', 'title'),
    68: ('Customer returns', 'csv', 'invoice previous org project id code date desc role amount currency', 'accounting'),
    69: ('Amended vouchers', 'xlsx', 'previous invoice revision org project reason id gl posting date role currency amount', 'controls'),
    70: ('Company postings', 'csv', 'entity org invoice project id date posting gl role currency amount', ''),
    71: ('Department allocation', 'xlsx', 'org invoice account project region provider id date desc role amount currency', 'intro controls'),
    72: ('Consulting services', 'xlsx', 'org invoice project id date work units desc role amount currency', 'metadata pages'),
    73: ('Purchase order register', 'tsv', 'invoice org id order vendor project date gl role currency amount', 'accounting'),
    74: ('Marketplace settlements', 'csv', 'org invoice partner project date id region sku quantity desc role amount currency', 'wrapped'),
    75: ('Storage subscriptions', 'xlsx', 'invoice org project id region zone resource tier date role currency amount', 'register controls'),
    76: ('Endpoint activity', 'json', 'org project invoice endpoint id model requests date region role amount currency', ''),
    77: ('Renewal schedule', 'csv', 'invoice org project sku tier id date seats contract role amount currency', 'metadata pages'),
    78: ('Prepaid services', 'xlsx', 'org invoice wallet project id provider region date desc role amount currency', 'tabs'),
    79: ('Pool utilization', 'tsv', 'id account org contract invoice project plan date desc units role currency amount', 'utf16 title'),
    80: ('Product credit advice', 'xlsx', 'invoice previous org id project sku reason date role currency amount', 'intro accounting'),
    81: ('Reissued charges', 'csv', 'org previous invoice revision project id date desc reason role amount currency', 'pages'),
    82: ('Corporate accounts', 'xlsx', 'org entity invoice account date project provider id role amount currency', 'metadata controls'),
    83: ('Shared service billing', 'csv', 'org invoice project account vendor id date desc role currency amount', 'metadata wrapped'),
}

COMMON = ('lines billed dual mismatch missing cents unsafe duplicate scale list '
          'mixed dual fractional credit billed unknown scoped lines scale due').split()
SPECIAL = (
    'billed credit due scoped mismatch',
    'paid paid lines due duplicate',
    'list billed credit scoped mixed',
    'reported reported reported near support',
    'reported reported support near fractional',
    'billed list lines scoped missing',
    'paid support lines credit mixed',
    'scoped billed reported list missing',
    'lines billed billed duplicate mixed',
    'revision revision billed credit mismatch',
    'sections sections billed scoped mixed',
    'sections scoped due billed duplicate',
)


def signature(number):
    _, transport, fields, conventions = DESIGNS[number]
    return dict(transport=transport, fields=sorted(fields.split()),
                conventions=sorted(set(conventions.split()) - {'bom'}))


def case(number, index):
    family = number % 12
    mode = (COMMON + SPECIAL[family].split())[index]
    if family == 8 and mode in {'credit', 'due'}:
        mode = 'billed'  # Pure credit memos, every detail is negative.
    currency = ('USD', 'EUR', 'USD', 'GBP', 'USD', 'JPY', 'USD', 'KWD')[(number + index) % 8]
    if mode in {'scale', 'cents', 'reported', 'support', 'unknown', 'mixed', 'near', 'fractional'}:
        currency = 'USD'
    bill = _bank.fact('reseal', number, index, mode, currency)
    month = bill['month']
    bill['month'] = str(int(month[:4]) - 3) + month[4:]
    for row in bill['rows']:
        row['date'] = row['date'].replace(month, bill['month'])
    return bill


LABELS = dict(invoice='Invoice ID', org='Account name', project='Project', work='Work order',
              id='Line ID', date='Service date', desc='Description', role='Line type',
              currency='Currency', amount='Amount', voucher='Voucher number', gl='GL account',
              posting='Posting date', partner='Partner ID', sku='SKU', provider='Provider',
              region='Region', resource='Resource ID', meter='Meter', units='Usage units',
              batch='Batch ID', model='Model', tokens='Tokens', requests='Requests',
              tier='Plan tier', seats='Seats', wallet='Wallet ID', contract='Contract ID',
              plan='Plan', previous='Original invoice ID', code='Reason code', revision='Version',
              reason='Reason', entity='Legal entity', account='Department', order='Purchase order',
              vendor='Vendor', quantity='Quantity', zone='Zone', endpoint='Endpoint',
              marker='Internal note')
DESCRIPTIONS = ('Support work', 'Software services', 'Partner services', 'Compute hours',
                'Inference requests', 'Seat rental', 'Prepaid service draw', 'Base commitment',
                'Returned service', 'Corrected service', 'Allocated services', 'Shared network')
ACTIONS = dict(dual='owner selects column', scale='owner confirms scale', mismatch='compare only',
               duplicate='identity unresolved', mixed='currencies differ', unknown='no currency',
               support='exclude activity', paid='exclude prior payment', unsafe='reject document',
               missing='statement incomplete', sections='separate entities',
               revision='competing versions', near='exclude estimate')


def schema(bill, fields):
    mode = bill['mode']
    labels = LABELS.copy()
    if mode in ('near', 'unknown', 'support', 'scale'):
        fields.remove('currency')
    if mode == 'sections' and 'entity' not in fields:
        fields.insert(0, 'entity')
    if mode in ('list', 'dual'):
        fields.insert(fields.index('amount'), 'alt')
        labels['alt'], labels['amount'] = (('Amount A', 'Amount B') if mode == 'dual'
                                           else ('List price', 'Net amount'))
    if mode == 'revision':
        fields.insert(fields.index('revision') + 1, 'status')
        labels['status'] = 'Approval status'
    labels['amount'] = dict(cents='Amount (USD cents)', reported='Reported cost',
                            scale='Amount (USD or USD cents)', near='Estimated cost',
                            paid='Amount paid', support='Usage credits consumed').get(mode, labels['amount'])
    fields.append('marker')
    return {field: labels[field] for field in fields}


def encode(tabs, fmt, flags, columns):
    if fmt == 'xlsx':
        return workbook(tabs)
    rows, = tabs.values()
    if fmt in ('json', 'jsonl'):
        records = [dict(zip(columns, row, strict=True)) for row in rows]
        if fmt == 'json':
            return json.dumps(records, indent=2).encode()
        return ''.join(json.dumps(r) + '\n' for r in records).encode()
    stream = io.StringIO(newline='')
    csv.writer(stream, delimiter='\t' if fmt == 'tsv' else ',').writerows(rows)
    if 'utf16' in flags:
        return b'\xff\xfe' + stream.getvalue().encode('utf-16-le')
    return stream.getvalue().encode('utf-8-sig' if 'bom' in flags else 'utf-8')


def render(bill):
    number, mode = bill['layout'], bill['mode']
    title, fmt, specification, grammar = DESIGNS[number]
    flags = grammar.split()
    name = title.lower().replace(' ', '-') + '.' + fmt
    labels = schema(bill, specification.split())
    headings = list(labels.values())
    primary = 'alt' if mode == 'dual' and bill['answer'] == 1 else 'amount'
    source = labels[primary]
    unit = dict(near='unknown', unknown='unknown', support='usage credits',
                scale='USD or USD cents', cents='USD cents').get(mode)
    tabs, coords = {}, []

    def money(value):
        if value == '':
            return ''
        if 'accounting' in flags and value.startswith('-'):
            return '(' + value[1:] + ')'
        return Decimal(value) if fmt == 'xlsx' else value

    def add(tab, row, role, **data):
        rows = tabs.setdefault(tab, [])
        rows.append(row)
        coords.append(dict(file=name, sheet=tab if fmt == 'xlsx' else '', row=len(rows),
                           role=role, **data))

    def fields(record):
        return [record.get(k, '') for k in labels]

    def header(tab):
        if 'metadata' in flags:
            add(tab, ['Customer', bill['org']], 'customer')
            add(tab, ['Service month', bill['month']], 'period')
            add(tab, [], 'spacer')
        if 'title' in flags:
            add(tab, [title, bill['org'], bill['month']], 'title')
        if fmt not in ('json', 'jsonl'):
            add(tab, headings, 'header')

    def line(tab, n):
        r = bill['rows'][n]
        key = r['id'].split('-')[-1]
        i, p = int(key), r['project']
        day = r['date']
        value, other = r['amount'], r['alt']
        if primary == 'alt':
            value, other = other, value
        if mode == 'support':
            value = str(120 * i)
        if mode == 'cents':
            value = str(int(Decimal(value) * 100))
        desc = DESCRIPTIONS[number % 12]
        if number % 12 == 7 and i > 1:
            desc = 'Overage'
        if r['role'] != 'charge':
            desc = dict(credit='Service credit', payment='Prior payment',
                        usage='Consumed units', tax='Tax')[r['role']]
        if 'wrapped' in flags:
            desc += '\nAssigned to team ' + p
        rev = '2'
        previous = bill['invoice'] + '-ORIG'
        if mode == 'revision':
            rev, previous = ('1', '') if p == 'A' else ('2', bill['invoice'])
        entity = bill['org'] + (' ' + p if mode == 'sections' else ' Trading')
        record = dict(invoice=r['statement'], org=bill['org'], project=p, work='WO-71' + key,
                      id=r['id'], date=day + ('T10:00:00Z' if 'clock' in flags else ''),
                      desc=desc, role=r['role'], currency=r['currency'], amount=money(value),
                      alt=money(other), voucher='PV-' + bill['invoice'], gl='410' + key,
                      posting=bill['month'] + '-26', partner='RS-302', sku='ST-' + p,
                      provider='Helm Services' if p == 'A' else 'Fern Storage',
                      region='East' if p == 'A' else 'West', zone=p + '-2', resource='VM-55' + key,
                      meter='Compute', units=8 * i, batch='R-' + key, model='Echoes-' + p,
                      tokens=10001 * i, requests=310 * i, tier='Standard', seats=i * 6,
                      wallet='WL-97' + p, contract='KT-8' + p, plan='Annual ' + p,
                      previous=previous, code='R0' + key, revision=rev, status='Unconfirmed',
                      reason='Service adjustment', entity=entity, account='Growth' if p == 'A' else 'Sales',
                      order='PO-391' + key, vendor='Mill Software', quantity=1, endpoint='api-' + p,
                      marker=bill['marker'] if i == 1 else '')
        info = dict(ledger_index=n, line=r['id'], statement=r['statement'], service=day, project=p,
                    value_field=source, column=headings.index(source) + 1, units=unit or r['currency'],
                    action='missing value' if value == '' else ACTIONS.get(mode, 'include signed amount'))
        if mode in ('dual', 'list'):
            info['alternative'] = labels['amount' if primary == 'alt' else 'alt']
        add(tab, fields(record), r['role'], **info)

    def control(tab, label, amount, invoice, p=''):
        row = dict(invoice=invoice, project=p, role=label, currency=bill['currency'], amount=money(amount))
        if mode == 'sections':
            row['entity'] = bill['org'] + ' ' + p
        if mode == 'revision':
            row['revision'] = '1' if p == 'A' else '2'
            row['status'] = 'Unconfirmed'
        if tab == 'Summary':
            cells = [invoice, label, bill['currency'], money(amount)]
            column = 4
        else:
            cells = fields(row)
            column = headings.index('Amount') + 1
        add(tab, cells, label, statement=invoice, project=p, value_field='Amount', column=column,
            amount=amount, units=bill['currency'], action='check only')

    if 'intro' in flags:
        add('Guide', [title], 'title')
        add('Guide', ['Statement', bill['invoice']], 'reference')
        add('Guide', ['Printed copies', 1], 'exclude setting')
    if 'register' in flags:
        add('Accounts', ['Project', 'Team', 'Office'], 'exclude directory')
        add('Accounts', ['A', 'Growth', 'East'], 'exclude directory')
        add('Accounts', ['B', 'Sales', 'West'], 'exclude directory')
    split = 'tabs' in flags
    grouped = split or mode in ('scoped', 'sections', 'revision')
    if not split:
        header('Details')
    k = 0
    for p in (('A', 'B') if grouped else ('',)):
        tab = 'Project ' + p if split else 'Details'
        if split:
            header(tab)
        for n, r in enumerate(bill['rows']):
            if p and r['project'] != p:
                continue
            if 'pages' in flags and k == 2:
                add(tab, [], 'spacer')
                add(tab, headings, 'repeated header')
            line(tab, n)
            k += 1
        if mode in ('scoped', 'sections', 'revision'):
            label = 'Project subtotal' if mode == 'scoped' else 'Invoice total'
            invoice = next(r['statement'] for r in bill['rows'] if r['project'] == p)
            control(tab, label, bill['subtotals'][p], invoice, p)
    if bill['printed'] is not None:
        tab = 'Summary' if 'controls' in flags or split else 'Details'
        if tab == 'Summary':
            add(tab, ['Invoice ID', 'Line type', 'Currency', 'Amount'], 'header')
        for key, label in [('printed', 'Invoice total'), ('opening', 'Prior balance'),
                           ('payment', 'Payment on prior balance'), ('due', 'Amount due')]:
            if bill[key] is not None:
                control(tab, label, bill[key], bill['invoice'])
    data = encode(tabs, fmt, flags, headings)
    if mode == 'unsafe':
        if fmt == 'xlsx':
            data = data[:-64]
        elif fmt in ('json', 'jsonl'):
            data = data.rstrip()[:-13]
        else:
            data = b'\x00\xff\x00\xfe' + data[:-11] + b'\x00\x00\x00'
        coords.append(dict(file=name, role='truncated envelope', action='reject document'))
    return [(name, data)], coords
