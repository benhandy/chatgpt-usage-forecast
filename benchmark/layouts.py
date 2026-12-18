"""Document grammar for fictional charge exports, independent of the importer.

A design fixes record shape, grouping, controls and transport. The economic
scenario controls whether particular values or claims appear in each design.
No application code or fixtures are consulted.
"""
import csv
import datetime
import io
import json
from decimal import Decimal

import ledger
from workbook import workbook

# Slug, transport, column roles in source order, document conventions.
# The first and second groups of twelve are the development lineages.
LAYOUTS = {
    0: ('invoice-register', 'csv', 'invoice id date desc role amount currency', 'plain'),
    1: ('ap-postings', 'tsv', 'posting org invoice gl project id role desc date currency amount', 'accounting'),
    2: ('channel-statement', 'xlsx', 'id provider desc project date role amount currency', 'intro pages'),
    3: ('mca-extract', 'csv', 'mca', 'mca'),
    4: ('inference-journal', 'jsonl', 'org id date project model tokens role currency amount', 'snake'),
    5: ('licence-roster', 'csv', 'date invoice id tier seats role amount currency', 'title bom'),
    6: ('wallet-movements', 'json', 'org invoice date id wallet desc role currency amount', 'camel'),
    7: ('allowance-detail', 'xlsx', 'invoice date id desc units rate role currency amount', 'cover parent'),
    8: ('credit-register', 'tsv', 'invoice previous date role desc id amount currency', 'trailing'),
    9: ('replacement-notice', 'csv', 'previous invoice revision id date desc role currency amount', 'intro blank'),
    10: ('group-accounts', 'xlsx', 'entity invoice date id project role desc currency amount', 'tabs cover'),
    11: ('closing-book', 'xlsx', 'invoice id project provider date desc role amount currency', 'summary splash'),
    12: ('paged-invoice', 'tsv', 'id date project desc quantity role amount currency', 'intro pages wrapped'),
    13: ('voucher-journal', 'xlsx', 'gl id org invoice date posting desc currency role amount', 'summary trailing'),
    14: ('partner-chargeback', 'json', 'provider project org invoice date region id role amount currency', 'snake'),
    15: ('legacy-cur-extract', 'csv', 'cur', 'cur'),
    16: ('model-meter', 'csv', 'model project date tokens requests id role currency amount', 'bom clock'),
    17: ('department-seats', 'xlsx', 'project tier id seats date desc role currency amount', 'bands intro'),
    18: ('prepaid-activity', 'tsv', 'id date org project wallet units role amount currency', 'title utf16'),
    19: ('reservation-log', 'jsonl', 'date org id desc units plan currency role amount', 'camel'),
    20: ('adjustment-advice', 'xlsx', 'invoice previous id date project desc role currency amount', 'meta accounting'),
    21: ('restatement-stream', 'json', 'invoice previous date id posting revision desc role amount currency', 'plain'),
    22: ('subsidiary-report', 'csv', 'org entity invoice project id date role currency amount', 'bands pages'),
    23: ('period-rollup', 'tsv', 'org project invoice provider date role desc id amount currency', 'parent blank'),
    # Evaluation. Structural combinations are held back together.
    24: ('borderau', 'csv', 'date invoice id account role desc amount currency', 'fr comma title dmy'),
    25: ('ledger-batch', 'jsonl', 'id invoice posting gl vendor date role amount currency', 'snake clock'),
    26: ('resale-close', 'xlsx', 'invoice id date partner sku project role amount currency', 'summary parent bands'),
    27: ('resource-book', 'xlsx', 'date region project provider meter id role currency amount', 'tabs meta parent'),
    28: ('meter-feed', 'json', 'project date model id region requests tokens role amount currency', 'camel clock'),
    29: ('roster-digest', 'tsv', 'id invoice date seats sku account role currency amount', 'intro parent utf16'),
    30: ('advance-ledger', 'xlsx', 'id wallet date units role desc project amount currency', 'bands splash trailing'),
    31: ('capacity-journal', 'csv', 'account id date units plan tier role currency amount', 'de comma pages dmy'),
    32: ('refund-entries', 'jsonl', 'org previous invoice id date code desc role amount currency', 'camel'),
    33: ('correction-log', 'tsv', 'invoice previous id date revision reason role amount currency', 'meta pages accounting'),
    34: ('account-roster', 'xlsx', 'invoice entity gl id role date project desc amount currency', 'bands title repeat'),
    35: ('department-close', 'csv', 'org invoice project gl date id provider role currency amount', 'meta parent bom'),
    # Final confirmation.
    36: ('remittance-copy', 'xlsx', 'invoice id date region desc role quantity amount currency', 'summary pages wrapped'),
    37: ('compras', 'csv', 'id gl posting date vendor invoice role amount currency', 'es dmy comma accounting'),
    38: ('partner-stubs', 'tsv', 'project vendor sku partner date id desc role currency amount', 'utf16 bands meta'),
    39: ('node-allocation', 'jsonl', 'org date project id region zone sku units role amount currency', 'snake clock'),
    40: ('meter-statement', 'xlsx', 'date id model project requests tokens region role currency amount', 'cover parent pages'),
    41: ('seat-events', 'json', 'date account id tier seats role invoice amount currency', 'snake clock'),
    42: ('credit-consumption', 'csv', 'date project id desc wallet tokens units role currency amount', 'meta pages wrapped'),
    43: ('pool-close', 'xlsx', 'plan project id date desc units rate role amount currency', 'tabs summary repeat'),
    44: ('abatement-note', 'csv', 'code account invoice previous id reason date role amount currency', 'title parent trailing'),
    45: ('rebill-batch', 'xlsx', 'date invoice id previous revision reason posting role currency amount', 'intro pages repeat'),
    46: ('division-journal', 'json', 'org entity invoice id vendor project gl date role currency amount', 'camel'),
    47: ('monthly-recap', 'tsv', 'date project account provider id region role desc amount currency', 'title bands parent'),
}


def signature(layout):
    """Ignore display names, file names, values, header language and field order."""
    _, transport, fields, flags = LAYOUTS[layout]
    structure = set(flags.split()) - {'de', 'fr', 'es', 'snake', 'camel', 'plain', 'bom'}
    return dict(transport=transport, fields=sorted(fields.split()), conventions=sorted(structure))


def plan(layout, index):
    """Fix the scenario mix independently of generated values."""
    family = layout % 12
    variants = {
        0: 'billed due credit scoped',
        1: 'lines due paid paid',
        2: 'scoped billed list due',
        3: 'reported reported scoped list',
        4: 'reported support support fractional',
        5: 'billed credit list due',
        6: 'lines support paid credit',
        7: 'billed list scoped reported',
        8: 'billed lines billed cents',
        9: 'billed revision revision revision',
        10: 'billed sections sections sections',
        11: 'scoped scoped due sections',
    }
    base = ('lines billed dual mismatch missing mixed unsafe duplicate cents lines scale '
            'billed list unknown dual billed lines scale fractional credit billed').split()
    mode = (base + variants[family].split())[index]
    if layout in (3, 15):
        mode = ('reported' if index < 17 else 'near' if index < 22 else 'unsafe')
    if family == 8 and mode in ('credit', 'list'):
        mode = 'billed'
    currency = ('USD', 'EUR', 'JPY', 'USD', 'GBP', 'USD', 'KWD', 'USD')[(index + layout) % 8]
    if mode in {'scale', 'cents', 'fractional', 'mixed', 'near', 'unknown', 'reported'}:
        currency = 'USD'
    return mode, currency


def case(layout, index):
    split = 'dev' if layout < 24 else 'eval' if layout < 36 else 'final'
    return ledger.fact(split, layout, index, *plan(layout, index))


HEADINGS = {
    'invoice': 'Invoice ID', 'id': 'Line ID', 'org': 'Account name', 'role': 'Line type',
    'desc': 'Description', 'project': 'Project', 'amount': 'Amount', 'currency': 'Currency',
    'date': 'Service date', 'previous': 'Original invoice ID', 'provider': 'Provider',
    'posting': 'Posting date', 'gl': 'GL account', 'account': 'Cost center',
    'entity': 'Legal entity', 'model': 'Model', 'tier': 'Plan tier', 'seats': 'Seats',
    'wallet': 'Wallet ID', 'rate': 'Unit rate', 'units': 'Usage units', 'plan': 'Plan',
    'quantity': 'Quantity', 'tokens': 'Input tokens', 'revision': 'Version',
    'region': 'Region', 'requests': 'Requests', 'vendor': 'Vendor', 'code': 'Reason code',
    'partner': 'Partner ID', 'sku': 'SKU', 'zone': 'Zone', 'meter': 'Meter',
    'reason': 'Reason', 'marker': 'Internal note',
}
TRANSLATIONS = {
    'fr': ('Facture', 'Ligne', 'Date de service', 'Libellé', 'Type', 'Montant', 'Devise'),
    'de': ('Beleg', 'Position', 'Leistungsdatum', 'Text', 'Typ', 'Betrag', 'Währung'),
    'es': ('Factura', 'Línea', 'Fecha de servicio', 'Concepto', 'Tipo', 'Importe', 'Moneda'),
}
TITLES = ('Service invoice', 'Accounts payable', 'Reseller statement', 'Cloud costs',
          'Model usage', 'Subscriptions', 'Prepaid activity', 'Commitment and overage',
          'Credit memo', 'Invoice amendment', 'Entity allocations', 'Consolidated close')


def names(f, fields, flags):
    labels = dict(HEADINGS)
    # Different billing offices use different reference vocabularies. Keep the
    # two cost choices and the unit question literal for the independent scorer.
    if f['split'] == 'eval':
        labels.update(id='Line reference', org='Billing account', invoice='Statement ID',
                      project='Project code', desc='Service detail', role='Entry type')
    elif f['split'] == 'final':
        labels.update(id='Entry ID', org='Customer', invoice='Invoice number',
                      project='Project name', desc='Narrative', role='Item type')
    for flag, translations in TRANSLATIONS.items():
        if flag in flags:
            labels.update(zip(('invoice', 'id', 'date', 'desc', 'role', 'amount', 'currency'),
                              translations))
    for key, label in list(labels.items()):
        if 'snake' in flags:
            labels[key] = label.lower().replace(' ', '_')
        if 'camel' in flags:
            parts = label.split()
            labels[key] = parts[0].lower() + ''.join(x.title() for x in parts[1:])
    mode = f['mode']
    if mode in ('scale', 'unknown', 'support'):
        fields.remove('currency')
    if mode == 'support':
        labels['amount'] = 'Usage credits consumed'
    if mode == 'paid':
        labels['amount'] = 'Amount paid'
    if mode == 'cents':
        labels['amount'] = ('USD cents', 'Amount (USD cents)', 'Charge in USD cents')[f['layout'] % 3]
    if mode == 'scale':
        labels['amount'] = 'Charge (USD or USD cents)'
    if mode == 'reported':
        labels['amount'] = 'Reported cost'
    if mode in ('dual', 'list'):
        fields.insert(fields.index('amount'), 'alt')
        labels['alt'], labels['amount'] = ('List price', 'Net amount')
        if mode == 'dual':
            labels['alt'], labels['amount'] = ('Cost A', 'Cost B')
    if mode in ('sections', 'revision', 'scoped') and 'project' not in fields:
        fields.insert(0, 'project')
    if mode in ('sections', 'revision') and 'invoice' not in fields:
        fields.insert(0, 'invoice')
    if mode == 'revision' and 'revision' not in fields:
        fields.insert(0, 'revision')
    if 'intro' not in flags and 'cover' not in flags and 'splash' not in flags:
        fields.append('marker')
    return [labels[key] for key in fields]


def amount(value, flags, transport):
    if value in ('', None):
        return ''
    if 'accounting' in flags and value.startswith('-'):
        value = '(' + value[1:] + ')'
    elif 'trailing' in flags and value.startswith('-'):
        value = value[1:] + '-'
    elif transport == 'xlsx':
        return Decimal(value)
    return value.replace('.', ',') if 'comma' in flags else value


def detail(f, row, flags, transport):
    mode, family, project = f['mode'], f['layout'] % 12, row['project']
    seq = int(row['id'].split('-')[-1])
    service = datetime.date.fromisoformat(row['date'])
    next_month = service.replace(day=28) + datetime.timedelta(days=5)
    date = row['date']
    if 'dmy' in flags:
        date = service.strftime('%d.%m.%Y' if 'de' in flags else '%d/%m/%Y')
    if 'clock' in flags:
        date += 'T14:20:00-04:00'
    desc = ('Hosting', 'Account support', 'Pass-through usage', 'CPU hours', 'Inference',
            'Editor licences', 'Wallet draw', 'Monthly minimum' if seq == 1 else 'Overage',
            'Service refund', 'Corrected service', 'Allocation', 'Shared services')[family]
    if row['role'] != 'charge':
        desc = {'credit': 'Service credit', 'tax': 'Tax', 'usage': 'Inference',
                'payment': 'Payment'}[row['role']]
    if 'wrapped' in flags:
        desc += '\nRegion ' + project
    value, alt = row['amount'], row['alt']
    if mode == 'dual' and f['answer'] == 1:
        value, alt = alt, value
    if mode == 'cents':
        value = str(int(Decimal(value) * 100))
    if mode == 'support':
        value = str(30 * seq + 8)
    revision = '2'
    previous = f['invoice'] + '-0'
    if mode == 'revision':
        # Neither submitted version is marked approved or final.
        revision, previous = ('1', '') if project == 'A' else ('2', f['invoice'])
    data = dict(row, date=date, invoice=row['statement'], org=f['org'],
                amount=amount(value, flags, transport), alt=amount(alt, flags, transport),
                posting=next_month.isoformat(), desc=desc, gl='610' + str(seq),
                provider='North Compute' if project == 'A' else 'Harbor Data',
                model='Compass-' + project, tier='Business', seats=11 * seq,
                wallet='W-' + project, tokens=37181 * seq, revision=revision,
                previous=previous, region='east' if project == 'A' else 'west',
                units=seq * 26, rate='', plan='Reserved pool ' + project, quantity=1,
                requests=108 * seq, vendor='Bay Systems', sku='SKU-' + project,
                zone='primary', meter='compute', code='CN-' + project,
                reason='Service adjustment', partner='PT-501', account='OPS-' + project,
                entity=f['org'] + (' ' + project if mode == 'sections' else ' Holdings'),
                marker=f['marker'] if seq == 1 else '')
    if 'rate' in LAYOUTS[f['layout']][2] and mode not in ('dual', 'scale', 'support'):
        if row['role'] == 'charge' and value and mode != 'cents':
            data['units'] = 10
            data['rate'] = amount(str(Decimal(value) / 10), flags, transport)
    return data


def named(f, kind):
    """Small projections of first-party cost fields. See layouts.md."""
    lines = []
    for row in f['rows']:
        project, day, charge = row['project'], row['date'], row['amount']
        if kind == 'cur':
            record = {
                'identity/LineItemId': row['id'],
                'bill/InvoiceId': f['invoice'],
                'lineItem/UsageAccountId': '11000000000' + ('1' if project == 'A' else '2'),
                'lineItem/LineItemType': 'Usage',
                'lineItem/UsageStartDate': day + 'T01:00:00Z',
                'lineItem/UsageEndDate': day + 'T02:00:00Z',
                'lineItem/ProductCode': 'AmazonEC2',
                'lineItem/UsageAmount': '1',
                'lineItem/CurrencyCode': row['currency'],
                'lineItem/UnblendedRate': charge,
                'lineItem/UnblendedCost': charge,
                'lineItem/LineItemDescription': 'Compute usage',
            }
            money, unit, rate = 'lineItem/UnblendedCost', 'lineItem/CurrencyCode', 'lineItem/UnblendedRate'
        else:
            record = {
                'invoiceId': f['invoice'], 'billingAccountName': f['org'], 'date': day,
                'meterName': 'Compute', 'subscriptionName': 'Compute ' + project,
                'resourceGroupName': 'RG-' + row['id'], 'quantity': '1', 'chargeType': 'Usage',
                'billingCurrency': row['currency'], 'costInBillingCurrency': charge,
                'paygCostInBillingCurrency': row['alt'],
            }
            money, unit, rate = 'costInBillingCurrency', 'billingCurrency', 'paygCostInBillingCurrency'
        if f['mode'] == 'near':
            # An altered feed carries an estimate without a denomination.
            del record[unit], record[rate]
            record[money + 'Estimate'] = record.pop(money)
        lines.append(list(record.values()))
    return list(record), lines


def encode(columns, sheets, transport, flags):
    if transport == 'xlsx':
        return workbook(sheets)
    rows = sheets['Detail']
    if transport in ('json', 'jsonl'):
        objects = [dict(zip(columns, row, strict=True)) for row in rows]
        if transport == 'json':
            return json.dumps(objects, ensure_ascii=False).encode()
        return ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in objects).encode()
    buf = io.StringIO(newline='')
    sep = '\t' if transport == 'tsv' else ';' if 'comma' in flags else ','
    csv.writer(buf, delimiter=sep).writerows(rows)
    raw = buf.getvalue()
    if 'utf16' in flags:
        return b'\xff\xfe' + raw.encode('utf-16-le')
    return raw.encode('utf-8-sig' if 'bom' in flags else 'utf-8')


def render(f):
    """Return files and a one-based audit map (logical records, including titles)."""
    slug, transport, fields, grammar = LAYOUTS[f['layout']]
    mode = f['mode']
    flags, fields = set(grammar.split()), fields.split()
    filename = slug + '.' + transport
    flat = transport in ('json', 'jsonl')
    audit, sheets = [], {}
    title = TITLES[f['layout'] % 12]
    if mode == 'support':
        title = 'Activity report'
    if mode == 'paid':
        title = 'Payment history'
    if mode == 'reported':
        title = 'Cost report'

    def put(sheet, cells, kind, **info):
        destination = sheets.setdefault(sheet, [])
        destination.append(cells)
        audit.append(dict(file=filename, sheet=sheet if transport == 'xlsx' else '',
                          row=len(destination), role=kind, **info))

    def record(sheet, cells, row, source):
        action = {
            'duplicate': 'identity unresolved', 'revision': 'version unresolved',
            'sections': 'separate statement', 'support': 'exclude usage',
            'paid': 'exclude payment', 'near': 'exclude estimate', 'mixed': 'separate currencies',
            'unknown': 'currency unknown', 'unsafe': 'reject document',
            'dual': 'choose column', 'scale': 'choose units',
        }.get(mode, 'include signed amount')
        if row['amount'] == '':
            action = 'amount missing'
        put(sheet, cells, row['role'], line=row['id'], statement=row['statement'],
            project=row['project'], service=row['date'], value_field=source,
            units=('undisclosed' if mode in ('unknown', 'near') else 'usage credits' if mode == 'support'
                   else 'USD cents' if mode == 'cents' else 'USD or USD cents' if mode == 'scale'
                   else row['currency']), action=action)

    if grammar in ('cur', 'mca'):
        columns, rows = named(f, grammar)
        put('Detail', columns, 'header')
        money = ('costInBillingCurrency' if grammar == 'mca' else 'lineItem/UnblendedCost')
        for row, cells in zip(f['rows'], rows, strict=True):
            record('Detail', cells, row, money + ('Estimate' if mode == 'near' else ''))
    else:
        columns = names(f, fields, flags)
        if 'dmy' in flags:
            columns[fields.index('date')] += ' (DD.MM.YYYY)' if 'de' in flags else ' (DD/MM/YYYY)'
        source = 'alt' if mode == 'dual' and f['answer'] == 1 else 'amount'
        heading = columns[fields.index(source)]
        if 'cover' in flags:
            put('Cover', [title], 'title')
            put('Cover', ['Customer', f['org']], 'metadata')
            put('Cover', ['Internal routing', f['marker']], 'exclude note')
        if 'splash' in flags:
            put('Read me', ['Export preferences'], 'title')
            put('Read me', ['Page size', 100], 'exclude setting')
            put('Read me', ['Reference', f['marker']], 'exclude note')
        if 'summary' in flags:
            put('Summary', [title, f['org']], 'title')
            put('Summary', ['Service month', f['month']], 'metadata')
            if f['printed'] is not None:
                put('Summary', ['Metric', 'Currency', 'Amount'], 'header')

        total_label = {'dev': 'Statement total', 'eval': 'Current charges total',
                       'final': 'Invoice total'}[f['split']]

        def control(tab, label, value, statement, project=''):
            data = dict(role=label, amount=amount(value, flags, transport),
                        currency=f['currency'], invoice=statement, project=project)
            cells = [data.get(key, '') for key in fields]
            target = columns[fields.index('amount')]
            if tab == 'Summary':
                cells = [label, f['currency'], data['amount']]
                target = 'Amount'
            put(tab, cells, label, statement=statement, project=project, amount=value,
                value_field=target, action='control only')

        grouped = mode in {'scoped', 'sections', 'revision'} or {'tabs', 'bands'} & flags
        tabs = ['Project A', 'Project B'] if 'tabs' in flags else ['Detail']
        for tab in tabs:
            if 'intro' in flags:
                put(tab, [title, f['org']], 'title')
                put(tab, ['Notes', f['marker']], 'exclude note')
                put(tab, [], 'spacer')
            if 'title' in flags:
                put(tab, [f['org'] + ' / ' + title + ' / ' + f['month']], 'title')
            if 'meta' in flags:
                put(tab, ['Account', f['org']], 'metadata')
                put(tab, ['Service month', f['month']], 'metadata')
                put(tab, [], 'spacer')
            if 'parent' in flags:
                parent = []
                for field in fields:
                    if field in ('amount', 'currency', 'alt'):
                        group = 'Values'
                    elif field in ('units', 'seats', 'tokens', 'rate', 'quantity', 'requests'):
                        group = 'Usage'
                    else:
                        group = 'Reference'
                    parent.append(group)
                put(tab, [v if not i or v != parent[i - 1] else '' for i, v in enumerate(parent)],
                    'header group')
            if not flat:
                put(tab, columns, 'header')
            if 'repeat' in flags and f['printed'] is not None and 'tabs' not in flags:
                control(tab, total_label, f['printed'], f['invoice'])
            count = 0
            for group in (('A', 'B') if grouped else ('',)):
                if 'tabs' in flags and tab != 'Project ' + group:
                    continue
                selected = [r for r in f['rows'] if not group or group == r['project']]
                if not selected:
                    continue
                if 'bands' in flags:
                    put(tab, ['Project ' + group], 'section')
                for row in selected:
                    if count == 2 and 'pages' in flags:
                        put(tab, [], 'spacer')
                        put(tab, columns, 'repeated header')
                    if count == 1 and 'blank' in flags:
                        put(tab, [], 'spacer')
                    data = detail(f, row, flags, transport)
                    record(tab, [data[key] for key in fields], row, heading)
                    count += 1
                if mode in ('sections', 'scoped', 'revision'):
                    label = 'Project subtotal' if mode == 'scoped' else 'Invoice total'
                    control(tab, label, f['subtotals'][group], selected[0]['statement'], group)

        if f['printed'] is not None:
            main = 'Summary' if 'summary' in flags else 'Detail'
            if 'tabs' in flags and main == 'Detail':
                main = 'Summary'
                put(main, ['Metric', 'Currency', 'Amount'], 'header')
            control(main, total_label, f['printed'], f['invoice'])
            if 'repeat' in flags and 'tabs' in flags:
                control(main, total_label, f['printed'], f['invoice'])
            if f['due'] is not None:
                for key, label in [('opening', 'Prior balance'), ('payment', 'Payment on prior balance'),
                                   ('due', 'Amount due')]:
                    control(main, label, f[key], f['invoice'])
    data = encode(columns, sheets, transport, flags)
    if mode == 'unsafe':
        # Truncated OOXML directory, incomplete JSON, or corrupt text encoding.
        if transport == 'xlsx':
            data = data[:-19]
        elif flat:
            data = data.rstrip()[:-1]
        else:
            data = b'\x00\x00\xff\xff\x00' + data + b'\n"broken record'
        audit.append(dict(file=filename, role='damaged document', action='reject'))
    files = [(filename, data)]
    if mode == 'lines' and f['index'] == 16:
        # No measurements or evidence of a completed deployment.
        plan = [['Project', 'Model', 'Target adoption', 'Status'], ['A', 'Compass-A', '60%', 'Planned']]
        payload = '\n'.join(','.join(row) for row in plan) + '\n'
        files.append(('rollout.csv', payload.encode()))
        audit.extend(dict(file='rollout.csv', row=i, role=label, action='exclude from charges')
                     for i, label in [(1, 'header'), (2, 'plan')])
    return files, audit
