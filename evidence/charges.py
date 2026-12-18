"""Conservative typed columns for ordinary itemized exports. All math uses ingest's scale."""
import calendar
import re
from datetime import date, datetime, timedelta
from decimal import Decimal

from .ingest import SCALE, display, money
from .tables import Invalid, Numeric, checkpoint

COST = {
    'amount', 'cost', 'charge', 'charges', 'billed', 'billedamount', 'billedcost',
    'invoiceamount', 'invoicedamount', 'lineamount', 'linecost', 'linetotal', 'subtotalamount',
    'total', 'totalamount', 'totalcost', 'extendedcost', 'extendedamount',
    'net', 'netamount', 'netcost', 'gross', 'grossamount', 'grosscost', 'actualcost',
    'listcost', 'listamount', 'listprice', 'discountedcost', 'spend', 'value', 'chargeamount',
    'pretaxcost', 'costinbillingcurrency', 'reportedcost', 'unblendedcost',
}
DATE = ('servicedate', 'usagedate', 'serviceperiodstart', 'periodstart', 'startdate',
        'servicestart', 'billingperiodstart', 'start', 'day', 'date', 'timestamp',
        'month', 'period', 'servicemonth', 'invoicedate', 'postingdate', 'posteddate')
END = ('periodendexclusive', 'serviceperiodendexclusive', 'endexclusive',
       'periodendinclusive', 'serviceperiodend', 'periodend', 'enddate', 'serviceend',
       'billingperiodend', 'end')
CURRENCY = ('currency', 'currencycode', 'billingcurrency', 'billingcurrencycode', 'ccy', 'iso4217')
KIND = ('linetype', 'type', 'kind', 'chargekind', 'linekind', 'chargetype', 'itemtype',
        'category', 'item', 'description', 'metric')
ID = ('lineid', 'lineitemid', 'invoicelineid', 'chargeid', 'transactionid', 'recordid')
ZERO = set('BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX VND VUV XAF XOF XPF'.split())
THREE = set('BHD IQD JOD KWD LYD OMR TND'.split())
TWO = set(('USD CAD EUR GBP AUD NZD INR CHF SEK NOK DKK HKD SGD CNY BRL MXN PLN CZK HUF '
           'TWD THB AED ZAR MYR PHP IDR TRY ILS SAR PKR BDT ARS COP PEN RON UAH RUB EGP KES').split())
SUPPORTED = TWO | ZERO | THREE
SETTLEMENT = {'previous balance', 'prior payment', 'current payment', 'payment', 'amount due'}
SUMMARY = {'subtotal', 'total'} | SETTLEMENT


class Question(Exception):
    def __init__(self, key, text, options, why):
        self.data = dict(key=key, text=text, options=options, why=why)


def require(condition, hint):
    if not condition:
        raise Invalid(hint)


def key(name):
    return re.sub('[^a-z0-9]', '', name.strip().lower()) if name.isascii() else ''


def letter(index):
    return (letter(index // 26 - 1) if index >= 26 else '') + chr(65 + index % 26)


def first(fields, names):
    return next((fields.index(k) for k in names if k in fields), None)


def amounts(fields):
    found = {}
    suffixes = tuple('in'+code.lower() for code in SUPPORTED)
    for i, field in enumerate(fields):
        if field.endswith(suffixes) and field[:-5] in COST:
            field = field[:-5]+field[-3:]
        part = re.fullmatch(r'([a-z]+?)(cents?|minorunits?|minor|[a-z]{3})?', field)
        numbered = re.fullmatch(r'(cost|amount|column|field)([a-z]|[1-6])(usd|usdcents)?', field)
        price = re.fullmatch(r'(?:(?:charge|amount|cost|billedamount|netamount)(?:in)?)?(usdorusdcents|usdorcents|usdollarsorcents|usdcents|uscents)', field)
        if numbered:
            found[i] = (numbered[1]+' '+numbered[2], 'cents-usd' if numbered[3]=='usdcents' else (numbered[3] or ''))
        elif price:
            found[i] = ('amount','usd?' if 'or' in price[1] else 'cents-usd')
        elif field in COST:
            found[i] = (field, '')
        elif part and part[1] in COST and (part[2] in ('cent', 'cents', 'minorunits', 'minorunit', 'minor')
                                           or part[2].upper() in SUPPORTED):
            found[i] = (part[1], part[2])
        elif field in ('cents', 'minorunits'):
            found[i] = ('amount', field)
    return found


def fmt(n, code):
    whole, _, rest = display(abs(n)).partition('.')
    if rest:
        rest = '.' + rest.ljust(3 if code in THREE else 2, '0')
    return ('−' if n < 0 else '') + ('$' if code == 'USD' else code + ' ') + f'{int(whole):,}' + rest


def kind(s, cloud):
    k = key(s)
    if cloud:
        return 'credit' if k in ('credit', 'refund') else 'tax' if k == 'tax' else 'service'
    require(not s or s.isascii(), 'Use plain line categories for charges and summaries.')
    if k in ('previousbalance','priorbalance','openingbalance','balanceforward','balancebroughtforward',
             'balancecarriedforward','balancefrompreviousinvoice','unpaidbalance','beginningbalance'):
        return 'previous balance'
    if k in ('paymentonpreviousbalance','paymentonpriorbalance','paymentappliedtopreviousbalance',
             'paymentappliedtopriorbalance','paymentagainstpreviousbalance','priorbalancepayment'):
        return 'prior payment'
    if k in ('paymentappliedtocurrentinvoice','paymentoncurrentinvoice','currentpayment'):
        return 'current payment'
    if k in ('payment','priorpayment','payments','paymentreceived','paymentsreceived','paymentapplied',
             'paymentsapplied','amountpaid','paid'):
        return 'payment'
    if k in ('totaldue','amountdue','balancedue','amountpayable','totalpayable','totalamountdue',
             'closingbalance','remainingbalance','outstandingbalance'):
        return 'amount due'
    if k in ('total','invoicetotal','statementtotal','grandtotal','newcharges','currentcharges',
             'currentchargestotal','currentperiodcharges','nettotal','totalnewcharges','totalcurrentcharges','totalamount','totalbilled','totalcharges'):
        return 'total'
    if k.startswith('subtotal') or k.endswith('subtotal'):
        return 'subtotal'
    require(not any(x in k for x in ('total','balance','payment','amountdue','amountpaid','carriedforward',
                                      'unpaid','carryover','pastdue','broughtforward','alreadyincluded',
                                      'netofcredit','aftercredits','afterdiscount','netofdiscount','creditsconsumed',
                                      'prepaidcredit','amountsettled','outstanding','previousinvoice',
                                      'includedabove','inclusiveoftax','taxincluded','aftercredit',
                                      'forecast','projected','estimated','proforma','rateper','priceper')),
            'Separate balances, already included adjustments and summaries from current charges.')
    require(k not in ('unit','rate','price','creditsused','creditsremaining','tokens','quantity','budget')
            and not any(word in k for word in
                        ('budget','priorcharge','previousperiod','priorperiod','priorinvoice','listprice',
                         'usagecredit','unitprice','unitrate','ratecard','alreadynetted','alreadyapplied',
                         'draft','provisional','unapproved','planned','cancelled','superseded','prepayment',
                         'amountpayable','prepaidpurchase','topup','nettedcredit','includedcredit',
                         'includescredit','includingtax','includingcredit','amountremaining')),
            'Separate rates, plans and previously included amounts from signed charges.')
    for category, names in (
        ('credit', ('credit', 'refund', 'rebate')), ('discount', ('discount',)),
        ('tax', ('tax', 'vat', 'gst', 'salestax')), ('adjustment', ('adjustment', 'correction')),
        ('setup', ('setup', 'onetime', 'installation')), ('fixed', ('fixed', 'subscription', 'seat', 'license')),
    ):
        if any(k.startswith(v) for v in names):
            return category
    return 'service'


def number(text, style, unit, code, row):
    hint = f'Row {row} needs a signed amount with the same decimal convention as the other lines.'
    require(len(text) <= 60 and bool(text), hint)
    if text.endswith('-'):
        require(re.fullmatch(r'[0-9][0-9., \u00a0\u202f]*-', text), hint)
        text = '-' + text[:-1].strip()
    typed = isinstance(text, Numeric)
    negative = text.startswith('(') and text.endswith(')')
    if negative:
        text = text[1:-1].strip()
    sign = -1 if negative or text.startswith('-') else 1
    if not negative:
        text = text.removeprefix('-') if text.startswith('-') else text.removeprefix('+')
    for sym, allowed in (('$', ('USD','CAD','AUD','NZD','HKD','SGD')), ('€', ('EUR',)),
                         ('£', ('GBP',)), ('¥', ('JPY', 'CNY')), (code, (code,))):
        if text.startswith(sym) or text.endswith(sym):
            require(code in allowed and not unit.startswith(('minor','cent')),
                    f'Check the currency and amount unit on row {row}.')
            text = text.removeprefix(sym).removesuffix(sym).strip()
            break
    if style == 'comma' and not typed:
        text = text.translate(str.maketrans(',.', '.,'))
    if ',' in text or any(ch.isspace() for ch in text):
        require(re.fullmatch(r'[0-9]{1,3}([, \u00a0\u202f])[0-9]{3}(?:\1[0-9]{3})*(?:\.[0-9]+)?', text), hint)
        text = re.sub(r'[,\s]', '', text)
    require(re.fullmatch(r'(?:[0-9]+(?:\.[0-9]{1,12})?|\.[0-9]{1,12})', text), hint)
    if unit.startswith(('minor','cent')):
        require('.' not in text and len(text) <= 17, f'Row {row} needs whole minor units.')
        digits = 0 if code in ZERO else 3 if code in THREE else 2
        require(not unit.startswith('cent') or digits == 2, 'Confirm currency and minor units before importing.')
        text = str(Decimal(text).scaleb(-digits))
    try:
        return sign * money(('0' if text.startswith('.') else '') + text)
    except ValueError:
        raise Invalid(hint) from None


def day(text, order, row):
    hint = f'Check the date on row {row}. Use YYYY-MM-DD or include an offset on a timestamp.'
    try:
        if re.fullmatch(r'[0-9]{4}[-/][0-9]{2}', text):
            start = date.fromisoformat(text.replace('/', '-') + '-01')
            return start, start.replace(day=calendar.monthrange(start.year, start.month)[1])
        m = re.fullmatch(r'([0-9]{1,2})[./-]([0-9]{1,2})[./-]([0-9]{4})', text)
        if m:
            left, right, year = map(int, m.groups())
            value = date(year, left, right) if order == 'mdy' else date(year, right, left)
        elif re.fullmatch(r'[0-9]{4}[-/][0-9]{2}[-/][0-9]{2}', text):
            value = date.fromisoformat(text.replace('/', '-'))
        else:
            require(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9:]+(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})', text), hint)
            value = datetime.fromisoformat(text.replace('Z', '+00:00')).date()
        return value, value
    except ValueError:
        raise Invalid(hint) from None


def dates(lines, fields, index, end, choices):
    if index is None:
        return None, None, '', False, None
    order = choices.get('dates')
    cached = {}
    pending = None
    for row, data in lines:
        for col in (index, end):
            if col is None or not (text := data.get(fields[col])) or text in cached:
                continue
            if re.fullmatch(r'[0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{4}', text):
                a, b, _ = map(int, re.split('[./-]', text))
                if max(a, b) > 12 and not order:
                    order = 'mdy' if b > 12 else 'dmy'
                if a != b and not order:
                    pending = (row, text)
            cached[text] = row
    if pending and order not in ('mdy', 'dmy'):
        row, text = pending
        raise Question('dates', f'Which date is on row {row}?',
                       [dict(value=k, label=day(text, k, row)[0].strftime('%B %-d, %Y')) for k in ('mdy', 'dmy')],
                       'This sets the date order for the whole table.')
    parsed = {s: day(s, order, row) for s, row in cached.items()}
    low, high, complete = None, None, True
    grains = set()
    unkeyed = []
    # A summary may be dated on the last day rather than a service
    # day, but an explicit service-month conflict invalidates the check.
    service = fields[index] not in ('invoicedate','postingdate','posteddate')
    months = set(fields) & {'month','period','servicemonth'}
    control_months = set()
    if service and (months or fields[index] in ('servicedate','usagedate','date')):
        for row, data in lines:
            if data['type'] in SUMMARY:
                control_months.update(data[m].replace('/','-')[:7] for m in months if data.get(m))
                if data.get(fields[index]):
                    control_months.add(parsed[data[fields[index]]][0].isoformat()[:7])
    for row, data in lines:
        if data['type'] in SUMMARY:
            continue
        text = data.get(fields[index])
        stop = data.get(fields[end]) if end is not None else None
        if not text:
            complete = False
            continue
        start, last = parsed[text]
        if service and (months or control_months):
            month = start.isoformat()[:7]
            require((not control_months or control_months == {month})
                    and all(not data.get(m) or data[m].replace('/','-')[:7] == month for m in months),
                    f'Row {row} falls outside the stated service month.')
        grains.add('month' if len(text)==7 else 'day')
        if len(text)>10 or (stop and len(stop)>10):
            # Display source calendar days, but never compare windows across
            # ambiguous offsets or overlapping instants.
            complete = False
        if stop:
            last = parsed[stop][1]
            if 'exclusive' in fields[end]:
                last = parsed[stop][0]
                if len(stop) <= 10 or datetime.fromisoformat(stop.replace('Z','+00:00')).time().isoformat() == '00:00:00':
                    require(last > date.min, f'Check the end date on row {row}.')
                    last -= timedelta(days=1)
            require(last >= start, f'Check the service window on row {row}.')
            if not any(data.get(k) for k in ID):
                unkeyed.append((start,last))
        elif end is not None:
            complete = False
        low, high = min(low or start, start), max(high or last, last)
    unkeyed.sort()
    require(all(a[1] < b[0] for a,b in zip(unkeyed,unkeyed[1:])),
            'Overlapping service periods need line IDs to distinguish charges.')
    convention = {'mdy': 'month first', 'dmy': 'day first'}.get(order, 'source calendar')
    label = 'Invoice' if fields[index] == 'invoicedate' else 'Posting' if fields[index].startswith('post') else 'Recorded'
    note = f'{label} dates {letter(index)} · {convention}'
    if end is not None:
        note += f' to {letter(end)} (' + ('exclusive' if 'exclusive' in fields[end] else 'inclusive') + ')'
    return low, high, note, complete and label == 'Recorded' and len(grains)==1, (fields[index], fields[end] if end is not None else None, grains)


def period(low, high):
    if not low:
        return 'Dates missing'
    if low == high:
        return low.strftime('%b %-d, %Y')
    if low.month == high.month and low.year == high.year:
        if low.day == 1 and high.day == calendar.monthrange(low.year, low.month)[1]:
            return low.strftime('%B %Y')
        return low.strftime('%b %-d') + high.strftime('–%-d, %Y')
    return low.isoformat() + ' to ' + high.isoformat()


def read_numbers(lines, field, unit, currency, style, positive_credit):
    # One unit and convention per call. Equal text and machine numbers
    # must remain distinct under a comma convention. Row sign checks
    # still run on every occurrence, including repeated credit values.
    cache = {}
    amounts = []
    for offset, (row, data) in enumerate(lines):
        if offset % 2048 == 0:
            checkpoint()
        code = data.get(currency, '').upper() or ('USD' if unit == 'cents-usd' else unit.upper())
        require(unit != 'cents-usd' or code == 'USD', f'Row {row} conflicts with USD cents.')
        require(code in SUPPORTED and (unit.upper() not in SUPPORTED or code == unit.upper()),
                f'Row {row} needs a supported currency code consistent with the amount column.')
        raw = data[field]
        token = (code, type(raw), raw)
        n = cache.get(token)
        if n is None:
            n = number(raw, style, unit, code, row)
            if len(cache) < 1024:
                cache[token] = n
        if data['type'] in ('credit', 'discount') and n > 0:
            require(positive_credit in ('subtract', 'signed'), 'Confirm the direction of credits.')
            if positive_credit == 'subtract':
                n = -n
        require(data['type'] not in ('payment','prior payment','current payment') or n <= 0,
                f'Row {row} needs a signed payment. Show payments that reduce the balance as negative.')
        amounts.append((code, n))
    return amounts


def candidates(lines, fields, cols, currency, choice):
    if 'amount' in choice:
        cols = {i: spec for i, spec in cols.items() if str(i) == choice['amount']}
    require(0 < len(cols) <= 6, 'Choose a table with up to six monetary columns.')
    options = []
    for i, (field, unit) in cols.items():
        if unit == 'usd?':
            require(len(cols)==1, 'Choose one amount before confirming its unit.')
            if choice.get('scale') in ('major','cents'):
                unit = 'USD' if choice['scale']=='major' else 'cents-usd'
                cols[i] = (field,unit)
            else:
                alternatives, totals = [], []
                for mode,label,scale in (('major','USD · dollars','USD'),('cents','USD cents','cents-usd')):
                    values = read_numbers(lines,fields[i],scale,currency,'dot',choice.get('credit'))
                    total = sum(n for (_,d),(_,n) in zip(lines,values) if d['type'] not in SUMMARY)
                    totals.append(total)
                    alternatives.append(dict(value=mode,label=label,detail=fmt(total,'USD')+' in charge lines'))
                raise Question('scale', f'Which unit does column {letter(i)} use?', alternatives,
                               'The two readings differ by ' + fmt(abs(totals[0]-totals[1]),'USD') + '.')
        samples, error = [], None
        # With no textual punctuation both conventions are identical.
        # Scan to the end before dropping an alternative.
        styles = ('dot', 'comma')
        if 'numbers' not in choice and not any(
                not isinstance(v, Numeric) and ('.' in v or ',' in v)
                for _, d in lines for v in (d[fields[i]],)):
            styles = ('dot',)
        for style in styles:
            if choice.get('numbers', style) != style:
                continue
            try:
                values = read_numbers(lines, fields[i], unit, currency, style, choice.get('credit'))
            except Invalid as e:
                if 'direction of credits' in str(e):
                    raise Question('credit', 'How does this export show positive credits?',
                                   [dict(value='subtract', label='Subtract from charges'),
                                    dict(value='signed', label='Keep the printed sign')],
                                   'This changes whether a positive credit reduces the bill.')
                error = error or e
                continue
            if samples and values == samples[0][-1]:
                continue
            samples.append((i, style, values))
        if not samples:
            raise error or Invalid('Check the number convention.')
        options.extend(samples)
    if len(options) > 1:
        ambiguous = len(cols) == 1
        choices = []
        for i, style, values in options:
            if not ambiguous and any(x['value'] == str(i) for x in choices):
                continue
            name = cols[i][0].replace('cost', ' cost').replace('amount', ' amount').strip().capitalize()
            if ' ' in cols[i][0]:
                name = cols[i][0].split()[0].capitalize() + ' ' + cols[i][0].split()[1].upper()
            if cols[i][1].startswith('cent'):
                name += ' (cents)'
            elif cols[i][1].startswith('minor'):
                name += ' (minor units)'
            item = dict(value=style if ambiguous else str(i), label=(
                ('1,234.56' if style == 'dot' else '1.234,56') if ambiguous else f'{letter(i)} · {name}'))
            if len({c for c, n in values}) == 1 and (ambiguous or len(options) == len(cols)):
                code = values[0][0]
                included = [(row, n) for (row, d), (_, n) in zip(lines, values) if d['type'] not in SUMMARY]
                example = ' · '.join(f'Row {r} {fmt(n,code)}' for r, n in included[:2])
                item['detail'] = fmt(sum(n for _, n in included), code) + ' in rows · ' + example
            choices.append(item)
        if len(options) == 2 and all('detail' in x for x in choices) and len({n[0] for opt in options for n in opt[2]}) == 1:
            def sum_rows(values):
                return sum(n for (_, d), (_, n) in zip(lines, values) if d['type'] not in SUMMARY)
            difference = abs(sum_rows(options[0][-1]) - sum_rows(options[1][-1]))
            comparison = 'The totals differ by ' + fmt(difference, options[0][-1][0][0]) + '.' if difference else 'The totals agree. Check the basis.'
        else:
            comparison = 'Compare the rows before choosing.'
        if ambiguous:
            raise Question('numbers', 'How are decimals written?', choices,
                           'A separator can mean thousands or a decimal point. ' + comparison)
        raise Question('amount', 'Which amount appears on the invoice?', choices,
                       comparison)
    return options[0]


def distinct(lines, fields, identifier):
    seen, loose, repeats = {}, set(), []
    entries = []
    for index, (row, d) in enumerate(lines):
        if index % 2048 == 0:
            checkpoint()
        if d['type'] in SUMMARY:
            entries.append((row,d))
            continue
        line = d.get(fields[identifier]) if identifier is not None else None
        scope = tuple(d.get(f) for f in ('provider','vendor','account','accountid','billingaccountid',
                                         'workspace','project','projectid','invoiceid','invoicenumber'))
        if line:
            ident = (scope, line)
            if ident in seen:
                require(seen[ident] == d, f'Conflicting line ID at row {row}. Keep just the current revision.')
                repeats.append(row)
                continue
            seen[ident] = d
        else:
            signature = tuple(d.values())
            require(signature not in loose, f'Row {row} repeats a charge without an ID. Include unique line IDs.')
            loose.add(signature)
        entries.append((row,d))
    return entries, repeats


# A project or provider control checks only its own rows. A global statement
# may follow it. Group by the requested dimensions, never by display labels.
DIMENSIONS = ('provider','vendor','account','accountid','billingaccountid','workspace','workspaceid',
              'project','projectid','workflow','workflowid','model','modelid','product','subscriptionid',
              'organizationid','region','team','department','costcenter','entity','entityid')


def control_scopes(lines, fields):
    available = set(DIMENSIONS).intersection(fields)
    result = {}
    shapes = set()
    for row,d in lines:
        if d['type'] not in SUMMARY:
            continue
        keys = tuple(sorted(k for k in available if d.get(k) and
                            key(d[k]) not in ('total','subtotal','grandtotal','statementtotal')))
        if keys and d['type'] not in SETTLEMENT:
            shapes.add(keys)
            require(len(shapes) <= 8 and len(result) < 100,
                    'Separate the report into fewer subtotal groups.')
            result[row] = keys
    return result, shapes


def settle(group, code, notes):
    """Keep cash movements out of expenses. Cross-check the second equation separately."""
    controls = group['account']
    require(group['parts'] and 'amount due' in controls,
            'Include the current charge lines and the amount due, or export charges separately.')
    require(len({'prior payment','current payment','payment'} & controls.keys()) <= 1,
            'Separate payments by period before checking this balance.')
    previous = controls.get('previous balance', (None, 0))[1]
    payment = sum(controls[k][1] for k in controls if k.endswith('payment'))
    if 'prior payment' in controls:
        require(previous >= -payment and 'previous balance' in controls,
                'Check the opening balance and the payment against it.')
    for label,(row,n) in controls.items():
        if label != 'amount due':
            notes.append(f'Row {row} · {label} {fmt(n,code)} · outside current charges')
    row, due = controls['amount due']
    group['checks'].append((row,'amount due',due,group['total'] + previous + payment - due))
    group['carry'] = previous + payment
    group['expected_due'] = group['total'] + group['carry']


def summarize(lines, fields, cols, profile, choice, *, weights=None):
    currency = profile['currency'] if profile else first(fields, CURRENCY)
    identifier = profile['id'] if profile else first(fields, ID)
    ix = profile['date'] if profile else first(fields, DATE)
    end = None if profile else first(fields, END)
    # Exclude replays before calculating *any* amount, including the alternatives
    # on a mapping question. Contradictory versions invalidate every alternative.
    for field in set(fields) & {'entity','legalentity','entityid','version','revision'}:
        require(profile or len({d.get(field) for _,d in lines if d.get(field)}) <= 1,
                'Separate entities and invoice revisions before totaling charges.')
    if not profile:
        for field in set(fields) & {'month','period','servicemonth'}:
            if any(d['type'] in SUMMARY and d.get(field) for _, d in lines):
                require(len({d.get(field) for _, d in lines if d.get(field)}) == 1,
                        'Separate the service months before checking totals.')
        if any(d['type'] in SETTLEMENT for _,d in lines):
            for field in set(fields) & set(DIMENSIONS):
                if any(d['type'] in SETTLEMENT and d.get(field) for _,d in lines):
                    require(len({d.get(field) for _,d in lines}) == 1,
                            'A payment or balance has a different scope. Check the account entries.')
    lines, repeats = distinct(lines, fields, identifier)
    low, high, date_note, dated, grain = dates(lines, fields, ix, end, choice)
    i, style, values = candidates(lines, fields, cols, fields[currency] if currency is not None else '', choice)
    if len(cols)==1 and cols[i][0].startswith(('column ', 'field ')) and 'amount' not in choice:
        require(len({code for code,_ in values})==1, 'Separate currencies before assigning a column.')
        total = sum(n for (_,d),(_,n) in zip(lines,values) if d['type'] not in SUMMARY)
        raise Question('amount', 'Does this column contain signed line amounts?',
                       [dict(value=str(i),label='Use column '+letter(i)+' as the line amount',
                             detail=fmt(total,values[0][0])+' in rows')],
                       'Check the original file. Quantities and rates cannot establish a charge.')
    unit = cols[i][1]
    notes = [date_note or 'No service dates', f'Amount {letter(i)} · ' +
             ('minor units' if unit.startswith(('minor', 'cent')) else 'major units') +
             (' · decimal comma' if style == 'comma' else ' · decimal point') +
             (' · currency ' + letter(currency) if currency is not None else '')]
    groups = {}
    rows = []
    scopes, shapes = control_scopes(lines, fields)
    running, closed = {}, set()
    for ordinal, ((row, d), (code, n)) in enumerate(zip(lines, values)):
        if ordinal % 2048 == 0:
            checkpoint()
        k = d['type']
        if code not in groups:
            groups[code] = dict(total=0, parts={}, checks=[], statement=None, trace=[],
                                leader=None, services=0, unscoped=0)
        g = groups[code]
        if k in SETTLEMENT:
            controls = g.setdefault('account', {})
            require(k not in controls, f'Row {row} repeats an account entry. Separate the statements.')
            controls[k] = (row,n)
            continue
        if k in SUMMARY:
            require(not profile and g['parts'], f'Check summary row {row}. Put totals below the line items.')
            if row in scopes:
                keys = scopes[row]
                bucket = (code, keys, tuple(d[x] for x in keys))
                require(bucket in running and bucket not in closed,
                        f'Row {row} needs a distinct group of charges above its subtotal.')
                closed.add(bucket)
                g['checks'].append((row,'group subtotal',n,running[bucket] - n))
                continue
            if k == 'total':
                require(g['statement'] is None, 'Use one statement total per currency and table.')
                g['statement'] = n
            g['checks'].append((row, k, n, g['total'] - n))
            continue
        require(g['statement'] is None, f'Row {row} follows a statement total. Separate the invoices.')
        line = d.get(fields[identifier]) if identifier is not None else None
        for keys in shapes:
            bucket = (code, keys, tuple(d.get(x) for x in keys))
            require(bucket not in closed, f'Row {row} follows a subtotal for the same group.')
            running[bucket] = running.get(bucket, 0) + n
        occurrences = weights[row] if weights else 1
        extended = n * occurrences
        g['total'] += extended
        g['parts'][k] = g['parts'].get(k, 0) + extended
        if k == 'service':
            g['services'] += occurrences
            if not g['leader'] or n > g['leader'][0]:
                g['leader'] = (n, row)
        if not (d.get('workflow') and d.get('project') and d.get('account') and d.get('provider')):
            g['unscoped'] += extended
        if len(g['trace']) < 10:
            g['trace'].append(f'Row {row} · {k} {fmt(n,code)}')
        rows.append(dict(d, currency=code, amount=display(n), lineid=line or ''))
    count = sum(weights.values()) if weights else len(rows)
    require(0 < count <= 100000 and len(groups) <= 12, 'Use 1 to 100,000 charge rows and up to 12 currencies.')
    notes.append(f'{count:,} lines counted once · {len(repeats)} duplicate IDs excluded' +
                 (' at rows ' + ', '.join(map(str,repeats[:10])) if repeats else ''))
    if profile:
        notes.append(profile['basis'])
    for code, g in groups.items():
        if 'account' in g:
            settle(g, code, notes)
        require(len(g['checks']) <= 100, 'Separate the invoice into fewer summary groups.')
        notes.extend(g['trace'])
        if count > 10:
            notes.append('First ten included lines shown per currency. Category totals cover all included lines.')
        if g['unscoped']:
            notes.append(f'{fmt(g["unscoped"],code)} lacks complete provider, account, project or workflow fields.')
        notes.append(' · '.join(k.capitalize() + ' ' + fmt(n,code) for k,n in g['parts'].items()))
        for row, k, n, diff in g['checks']:
            notes.append(f'Row {row} · {k} {fmt(n,code)} excluded · ' +
                         (f'difference {fmt(diff,code)}' if diff else 'exact match'))
        notes.append(f'{code} · {fmt(g["total"],code)} in lines · no rounding')
    scoped = {tuple(d.get(f) for f in DIMENSIONS) for d in rows if d['type'] in ('service','fixed')}
    if not any(any(s[:9]) for s in scoped):
        scoped.clear()
    require(profile or not {'invoiceid','invoicenumber'} <= set(fields),
            'Use one invoice identifier column to separate statements and revisions.')
    invoices = {d.get('invoiceid') or d.get('invoicenumber') for _,d in lines} - {None, ''}
    require(profile or len(invoices)<=1, 'Use one invoice identifier per table. Separate revised statements.')
    return dict(rows=rows, count=count, groups=groups, invoices=invoices, grain=grain, low=low, high=high, dates=period(low, high), dated=dated,
                scope=scoped, notes=notes, field=fields[i], column=i, basis=profile and profile['name'])
