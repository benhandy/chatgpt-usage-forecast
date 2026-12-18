"""Check printed extensions and settlement independently, in integer trillionths."""
from datetime import date
from decimal import Decimal, localcontext
import re
import unicodedata

from .charges import SUPPORTED, ZERO, THREE, Invalid, Question, require
from .folio import field
from .ingest import SCALE, display, money
from .tables import Numeric, SheetNumber, checkpoint

CONTROLS = ('subtotal', 'prior', 'paid', 'payable')
ALLOCATIONS = {'invoice_payment', 'invoice_credit', 'account_credit'}
LABELS = ('New charges', 'Opening balance', 'Payments subtracted', 'Printed due')
ADJUSTMENTS = {'billed':'Invoice total', 'tax':'Tax', 'promotion':'Promotional credit',
               'shipping':'Shipping', 'discount':'Discount subtracted'}
FORMAT = 'Check the number format, units and precision throughout this invoice.'


class Mismatch(Invalid):
    def __init__(self, kind, message):
        self.kind = kind
        super().__init__(message)


def _worksheet_tail(text):
    # 16 significant digits with exactly one trailing place off a cent.
    # Restrict this exception to typed cells below our 10^-12 resolution.
    # Never round a text price, a JSON decimal, or a quantity.
    return (isinstance(text, SheetNumber)
            and re.fullmatch(r'-?[1-9][0-9]{0,2}\.[0-9]{13,15}', text)
            and len(text.lstrip('-')) == 17)


def _amount(text, style):
    if _worksheet_tail(text):
        with localcontext() as ctx:
            ctx.prec = 24
            value = Decimal(text)
            nearest = value.quantize(Decimal('0.01'))
            require(abs(value-nearest) == Decimal(1).scaleb(value.as_tuple().exponent), FORMAT)
            text = SheetNumber(str(nearest))
    return _number(text, style)


def _number(text, style):
    native = isinstance(text, Numeric)
    text = text.strip()
    if not native:
        if style == 'comma':
            text = text.translate(str.maketrans('.,', ',.'))
        # Some exports group only the final three digits. Keep both
        # readings alive when every amount has the same trailing scale.
        if re.fullmatch(r'-?[1-9][0-9]{3,},000', text):
            text = text.replace(',', '')
        if text in ('0,000','-0,000'):
            return 0
        if re.fullmatch(r'-?[1-9][0-9]{0,2}(,[0-9]{3})+(\.[0-9]+)?', text):
            text = text.replace(',', '')
    try:
        return -money(text[1:]) if text.startswith('-') else money(text)
    except ValueError:
        raise Invalid(FORMAT) from None


def _scope(doc, workspace):
    require(len(doc.disputes) + len(doc.dispute_ids) <= 10,
            'Review all contested lines with the issuer before using this balance.')
    fields = {}
    for role, value, loc in doc.fields:
        if role == 'reference':
            continue
        if role in fields:
            previous, source = fields[role]
            if previous != value or role in (*CONTROLS, *ADJUSTMENTS, *ALLOCATIONS):
                label = role.replace('_', ' ')
                raise Mismatch(role, f'Check the {label} at {source} and {loc}. Ask the issuer for one consistent statement.')
        fields[role] = value, loc
    if {'invoice_payment', 'invoice_credit'} & fields.keys():
        require(not {'prior', 'paid', 'account_credit'} & fields.keys(),
                'Separate this invoice’s payments and credits from account activity.')
    if 'account_credit' in fields:
        require('prior' in fields and 'paid' in fields,
                'Include the opening balance and payments for this account credit.')
    if 'expected' in fields and fields['expected'][0] != str(len(doc.lines)):
        raise Mismatch('count', 'The number of lines differs from the stated count. Export all pages.')
    invoice_sum = doc.register and 'payable' in fields and not {'prior','paid'} & fields.keys()
    require('currency' in fields and ('subtotal' in fields or invoice_sum) and ('invoice' in fields or 'internal' in fields),
            'Include the invoice number, currency and item subtotal.')
    require(fields['currency'][0] in SUPPORTED, 'Use one supported currency code.')
    require('internal' not in fields or 'invoice' not in fields,
                'Check how the internal ID relates to the printed invoice number.')
    if workspace is not None and 'workspace' in fields:
        require(fields['workspace'][0] == workspace, 'Check the authorized workspace.')
    for key in ('issued','due_date','start','end'):
        if key in fields:
            try:
                require(date.fromisoformat(fields[key][0]).isoformat() == fields[key][0], 'Use ISO dates.')
            except ValueError:
                raise Invalid('Check the statement dates. Use YYYY-MM-DD.') from None
    if 'start' in fields and 'end' in fields:
        require(all('service_date' not in r or fields['start'][0] <= r['service_date'][0] <= fields['end'][0]
                    for r in doc.lines), 'Check service dates against the statement period.')
        require('period' not in fields and not any('period' in row for row in doc.lines),
                'Check overlapping service date fields.')
        require(fields['start'][0] <= fields['end'][0], 'Check service dates.')
    require(0 < len(doc.lines) <= 100000, 'Include all itemized charges, up to 100,000 lines.')
    seen = set()
    for row in doc.lines:
        require({'amount','description'} <= row.keys() and ('qty' in row) == ('rate' in row)
                and ('basis' not in row or 'rate' in row),
                'Include quantity, unit price, description and amount on each line.')
        # The description can carry the row's financial role even when
        # all numeric columns happen to balance after a duplicate pair.
        description, loc = row['description']
        label = re.sub('[^a-z]', '', unicodedata.normalize('NFKD',description).casefold())
        require(not re.search('total|summar|disput|contest|payment|balanc|amountdue|payable', label) and
                all(field(name) not in (*CONTROLS, 'dispute', 'billed', 'invoice', 'internal', 'workspace', 'account', 'currency', 'expected') for name in (description, label)),
                f'{loc}. Separate settlement and dispute records from itemized charges.')
        require(not re.search(r'void|cancelled|canceled|superseded|paidin|amountpaid|waived|reversed|estimate|draft|proforma|provisional', label),
                f'{loc}. Confirm which lines are still active.')
        if 'tax' in fields:
            require(not re.search(r'\b(?:tax|vat|gst|hst)\b', description, re.I),
                    f'{loc}. Check whether the line already includes the separate tax.')
        if 'qty' not in row and not doc.register:
            require(field(description) not in ADJUSTMENTS and label not in ('receipt','previousinvoicenumber'),
                    f'{loc}. Separate adjustments and references from item amounts.')
        if 'period' in fields and 'period' in row:
            require(fields['period'][0] == row['period'][0], 'Check the billing period on every line.')
        if 'line' in row:
            require(row['line'][0].strip() not in seen, 'Check repeated line identifiers before combining charges.')
            seen.add(row['line'][0].strip())
    return fields


def _show(n, code):
    whole, _, fraction = display(abs(n)).partition('.')
    places = 0 if code in ZERO else 3 if code in THREE else 2
    fraction = fraction.ljust(places, '0')
    return f"{code} {'−' if n < 0 else ''}{int(whole):,}" + ('.' + fraction if fraction else '')


def _denominated(value, code, style):
    """A currency marker corroborates the header. Never infer FX from it."""
    if re.match(r'^[A-Za-z]{3} ', value):
        if not value.startswith(code + ' '):
            raise Mismatch('currency', 'The line and invoice currencies differ. Request a single currency.')
        value = value[4:]
    return _amount(value, style)


def _read(doc, fields, style):
    code = fields['currency'][0]

    def cash(value):
        return _denominated(value, code, style)

    subtotal, prior, paid, due = [cash(fields[k][0]) if k in fields else None
                                 for k in CONTROLS]
    if 'invoice_payment' in fields:
        paid = cash(fields['invoice_payment'][0])
    credit = next((cash(fields[k][0]) for k in ('invoice_credit','account_credit') if k in fields), None)
    rows = []
    for i, row in enumerate(doc.lines):
        if i % 128 == 0:
            checkpoint()
        qty = _number(row['qty'][0], style) if 'qty' in row else None
        rate = cash(row['rate'][0]) if 'rate' in row else None
        amount = cash(row['amount'][0])
        basis = row.get('basis', ('1',))[0]
        require(basis in ('1','1000','1000000'), 'Confirm the number of units covered by each price.')
        rows.append((qty, rate, amount, int(basis)))
    if subtotal is None:
        subtotal = sum(row[2] for row in rows)
    disputes = {(name, _number(raw, style)) for name, raw, _ in doc.disputes}
    by_id = {r['line'][0]: i for i,r in enumerate(doc.lines) if 'line' in r}
    for line, raw, loc in doc.dispute_ids:
        require(line in by_id, f'{loc}. Check the disputed line reference.')
        disputes.add((by_id[line], _number(raw, style)))
    adjustments = {k:cash(fields[k][0]) for k in ADJUSTMENTS if k in fields}
    receipts = [_number(value, style) for value, _ in doc.receipts]
    return adjustments.get('billed',subtotal), prior, paid, due, rows, disputes, subtotal, adjustments, receipts, credit


def _check(doc, fields, values):
    subtotal, prior, paid, due, rows, disputes, printed_lines, adjustments, receipts, credit = values
    code = fields['currency'][0]

    def show(n):
        return _show(n, code)

    notes = []
    adjusted = [(v, loc) for k, (v, loc) in fields.items()
                if (k in CONTROLS or k in ADJUSTMENTS or k in ALLOCATIONS) and _worksheet_tail(v)]
    matches = {}
    unkeyed = set()
    for i, (qty, rate, amount, basis) in enumerate(rows):
        if i % 128 == 0:
            checkpoint()
        row = doc.lines[i]
        kind = row.get('kind', ('',))[0]
        require(not kind or (kind == 'credit' and amount <= 0) or (kind in ('charge','tax') and amount >= 0),
                'Confirm the signs of charges and credits.')
        loc = row['amount'][1]
        if 'line' not in row:
            identity = tuple(row.get(k, ('',))[0].strip().casefold()
                             for k in ('description', 'asset', 'period', 'team', 'region'))
            fingerprint = identity, qty, rate, amount, basis
            require(fingerprint not in unkeyed,
                    f'{loc}. These lines look identical. Request distinct line IDs for separate purchases.')
            unkeyed.add(fingerprint)
        adjusted.extend(row[k] for k in ('rate', 'amount') if k in row and _worksheet_tail(row[k][0]))
        label = re.sub('[^a-z]', '', unicodedata.normalize('NFKD', row['description'][0]).casefold())
        if label == 'creditreversal':
            require(amount >= 0, f'{loc}. Check the sign of the credit reversal.')
        elif re.search('refund|discount|rebate|credit|^return$', label):
            require(amount <= 0, f'{loc}. Ask the issuer for a signed credit or discount.')
        if 'rate' in row and _worksheet_tail(row['rate'][0]):
            # One final-place unit times quantity must stay below the
            # ledger resolution. Compare integers without decimal rounding.
            places = len(row['rate'][0].partition('.')[2])
            require(abs(qty) < basis * 10**places, f'{loc}. Request an exact unit price.')
        if qty is None:
            if i < 100:
                notes.append(f'{loc} · Printed line {show(amount)}')
        else:
            product, remainder = divmod(qty * rate, basis * SCALE)
            require(not remainder, f'{loc}. Ask the issuer how this line was rounded.')
            equation = f'{display(qty)} × {show(rate)}' + (f' per {basis}' if basis != 1 else '')
            if amount != product:
                direction = 'higher' if amount > product else 'lower'
                raise Mismatch('product', f'{loc} · {equation} gives {show(product)}. '
                               f'The printed {show(amount)} is {show(abs(amount-product))} {direction}. '
                               'Ask the issuer to verify the line price.')
            if i < 100:
                notes.append(f'{loc} · {equation} = {show(amount)}')
        key = (row['description'][0], amount)
        if (i, amount) in disputes:
            require(key not in disputes, 'Use a single reference for each disputed item.')
            key = (i, amount)
        if key in disputes:
            require(key not in matches, 'Ask for a unique line reference for each dispute.')
            matches[key] = loc
    require(len(disputes) == len(doc.dispute_ids) + len(doc.disputes),
            'Ask the issuer for one annotation per disputed line.')
    require(matches.keys() == disputes, 'Match each dispute to one signed line amount and description.')
    require(paid is None or paid >= 0, 'Confirm whether this payment is a reversal.')
    if credit is not None:
        require(credit >= 0 and adjustments.get('tax', 0) >= 0, 'Supply applied credits as positive deductions.')
        require(not any(r[2] < 0 for r in rows) and not {'discount','promotion'} & fields.keys(),
                'Confirm that this credit is separate from reductions already in the invoice.')
    if receipts:
        if min(receipts) < 0 or sum(receipts) != paid:
            raise Mismatch('paid', 'The receipts differ from the payments on the statement. Check the payment records.')
        subject = 'One receipt matches' if len(receipts) == 1 else f'{len(receipts)} receipts match'
        notes.append(f'{subject} {show(paid)} paid. Counted once.')
        for (raw, loc), value in zip(doc.receipts[:100], receipts):
            notes.append(f'{loc} · Payment {show(value)}')
    if adjustments:
        require('billed' in adjustments and adjustments.get('promotion',0) <= 0,
                'Include the invoice total and show promotional credits as negative amounts.')
        require(adjustments.get('shipping', 0) >= 0 and adjustments.get('discount', 0) >= 0,
                'Check the signs of shipping and discount amounts with the issuer.')
        calculated = (printed_lines + adjustments.get('tax', 0) + adjustments.get('promotion', 0)
                      + adjustments.get('shipping', 0) - adjustments.get('discount', 0))
        if calculated != subtotal:
            direction = 'higher' if subtotal > calculated else 'lower'
            raise Mismatch('billed', f"{fields['billed'][1]}. The invoice total is "
                           f'{show(abs(subtotal-calculated))} {direction} than {show(calculated)} '
                           'after adjustments. Check with the issuer.')
        for key, value in adjustments.items():
            label = ADJUSTMENTS[key]
            notes.append(f'{fields[key][1]} · {label} {show(value)}')
    # An invoice may show just its own payable. It says nothing about
    # the account's opening balance or payment history. Never impute zero.
    checks = []
    if 'subtotal' in fields:
        checks.append(('subtotal', sum(r[2] for r in rows), printed_lines))
    else:
        notes.append(f'Item sum {show(printed_lines)} · No separate subtotal supplied.')
    # The invoice equation contains no account opening term. A plain
    # account payment still needs its corresponding opening balance.
    invoice_payment = 'invoice_payment' in fields
    if due is not None and (invoice_payment or (prior is None) == (paid is None)):
        expected = subtotal
        formula = show(subtotal)
        if prior is not None:
            expected += prior
            formula += f' + ({show(prior)})'
        for deduction in (paid, credit):
            if deduction is not None:
                expected -= deduction
                formula += f' − ({show(deduction)})'
        checks.append(('payable', expected, due))
    for role, actual, printed in checks:
        if actual != printed:
            direction = 'higher' if printed > actual else 'lower'
            raise Mismatch(role, f'{fields[role][1]}. The printed {role} is {show(abs(actual-printed))} '
                           f'{direction} than the calculated {show(actual)}. Ask for a corrected statement.')
    if len(rows) > 100:
        notes.append(f'Showing the first 100 of {len(rows):,} checked lines.')
    for key, loc in matches.items():
        notes.insert(0, f'{loc} · {show(key[1])} disputed. Already counted once.')
    notes.extend(f'{loc} · dispute annotation only' for _,_,loc in (doc.disputes + doc.dispute_ids)[:100])
    if checks and checks[-1][0] == 'payable':
        for role in sorted(ALLOCATIONS & fields.keys()):
            label = role.replace('_', ' ').capitalize()
            notes.append(f'{fields[role][1]} · {label} applied {show(paid if role == "invoice_payment" else credit)}')
        notes.insert(0, f'{formula} = {show(due)}')
    for role in ('invoice', 'internal', 'account', 'currency'):
        sources = [loc for k, _, loc in doc.fields if k == role]
        if sources:
            label = {'internal': 'Invoice ID', 'invoice': 'Invoice number'}.get(role, role.capitalize())
            suffix = f' · consistent across {len(sources)} entries' if len(sources) > 1 else ''
            notes.append(f'{sources[0]} · {label}{suffix}')
    labels = (f'Item subtotal {show(printed_lines)}', *LABELS[1:]) if adjustments else LABELS
    notes.extend(f'{fields[k][1]} · {label}' for k,label in zip(CONTROLS,labels) if k in fields)
    if adjusted:
        require(len(adjusted) <= 100, 'Export amounts with exact decimal precision.')
        notes.extend(f'{loc} · Worksheet precision: {v} checked as {show(_amount(v, "dot"))}'
                     for v,loc in adjusted)
    return notes


def review(doc, choices, item, workspace):
    fields = _scope(doc, workspace)
    code = fields['currency'][0]
    readings = {}
    for style in ('dot','comma'):
        try:
            readings[style] = _read(doc, fields, style)
        except Mismatch:
            raise
        except Invalid:
            continue
    require(readings, FORMAT)
    style = choices.get('numbers')
    ambiguous = len(readings) == 2 and readings['dot'] != readings['comma']
    missing = [label for key, label in zip(CONTROLS, ('subtotal','opening balance','payments','amount due'))
               if key not in fields and (key == 'payable' or 'prior' in fields or 'paid' in fields)]
    if ambiguous and missing:
        raise Invalid('Request a complete statement with an explicit decimal convention.')
    if ambiguous:
        options = []
        for k, values in readings.items():
            _check(doc, fields, values)
            options.append(dict(value=k, label='Point for decimals (1.50)' if k == 'dot' else 'Comma for decimals (1,50)',
                                detail=f'{_show(values[0],code)} charged · {_show(values[3],code)} due'))
        if not style:
            raise Question('numbers','Which decimal mark does this invoice use?', options,
                           'Both readings add up. Check a known price before choosing.')
    style = style or next(iter(readings))
    require(style in readings, FORMAT)
    values = readings[style]
    notes = _check(doc, fields, values)
    subtotal, prior, paid, due, rows, disputes, printed_lines, adjustments, receipts, credit = values
    item.update(role='Invoice', notes=notes)
    if ambiguous:
        notes.insert(0, 'Decimal convention confirmed for this file only.')
    amount_only = any(row[0] is None for row in rows)
    limit = ' Check unpriced lines with the issuer. Some unit prices were unavailable.' if amount_only else ''
    if missing:
        # A display-only finding, never a feed into agent metrics or analysis.
        request = 'Ask the issuer for the ' + ' and '.join(missing) + '.'
        if workspace is None and not disputes:
            item['checked_lines'] = f'We checked {_show(subtotal,code)} in new charges.{limit} We can’t confirm the balance.'
        elif disputes:
            request += ' A dispute also needs review before payment.'
        if workspace is not None:
            item['notes'] = []
        raise Invalid(request)
    detail = f'{_show(subtotal,code)} in new charges. The lines and balance add up.' + limit
    if receipts:
        subject = 'One receipt matches' if len(receipts) == 1 else f'{len(receipts)} receipts match'
        detail = (f'{_show(subtotal,code)} in new charges. '
                  f'{subject} the payment total. We counted it once.' + limit)
    if prior is None:
        detail = f'The printed amount due matches new charges.{limit} No account history was checked.'
    if ALLOCATIONS & fields.keys():
        parts = [f'{_show(subtotal,code)} in new charges.']
        if prior is not None:
            parts.append(f'Opening balance {_show(prior,code)}.')
        if paid is not None:
            parts.append(f'{_show(paid,code)} paid.')
        if credit is not None:
            parts.append(f'{_show(credit,code)} in separate credits applied.')
        detail = ' '.join(parts) + limit
        if prior is None:
            detail += ' This balance covers only this invoice.'
    if any('Worksheet precision:' in note for note in notes):
        detail += ' Check the worksheet rounding in the evidence.'
    if disputes:
        amounts = ', '.join(_show(value,code) for _,value in sorted(disputes, key=lambda pair: pair[1]))
        detail += f' The dispute ({amounts}) is already included. Check it with the issuer before paying.'
    result = dict(title=_show(due,code), caption='statement balance · ' + ('Dispute open' if disputes else 'Arithmetic checked'),
                  detail=detail, total=display(subtotal), due=display(due), currency=code,
                  due_authority='printed and checked', reconciled=True, contested=bool(disputes),
                  bridge=[dict(label=label,amount=_show(amount,code))
                          for label,amount in zip(LABELS,(subtotal,prior,-paid if paid is not None else None,due))
                          if amount is not None],
                  facts=['The balance is a statement amount. Payment is not authorized.'])
    if credit is not None:
        result['bridge'].insert(-1, dict(label='Credits subtracted', amount=_show(-credit, code)))
    if doc.register:
        notes.append('Posted credits and payments reduce the balance. Parentheses indicate negative amounts.')
    if prior is None:
        result['invoice_only'] = True
        result['facts'] = ['Only this invoice was checked. Payment is not authorized.']
        result['caption'] = result['caption'].replace('statement balance', 'invoice amount due')
    if 'due_date' in fields:
        notes.append(f"{fields['due_date'][1]} · Due date {fields['due_date'][0]}")
    if 'issued' in fields:
        notes.append(f"{fields['issued'][1]} · Issued {fields['issued'][0]}")
    if 'start' in fields and 'end' in fields:
        require(all('service_date' not in r or fields['start'][0] <= r['service_date'][0] <= fields['end'][0]
                    for r in doc.lines), 'Check service dates against the statement period.')
        result.update(from_date=fields['start'][0], to_date=fields['end'][0])
    return result
