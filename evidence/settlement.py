"""Check printed extensions and settlement independently, in integer trillionths."""
from datetime import date
import re

from .charges import SUPPORTED, ZERO, THREE, Invalid, Question, require
from .ingest import SCALE, display, money
from .tables import Numeric, checkpoint

CONTROLS = ('subtotal', 'prior', 'paid', 'payable')
LABELS = ('New charges', 'Opening balance', 'Payments subtracted', 'Printed due')
FORMAT = 'Check the number format, units and precision throughout this invoice.'


class Mismatch(Invalid):
    def __init__(self, kind, message):
        self.kind = kind
        super().__init__(message)


def _number(text, style):
    native = isinstance(text, Numeric)
    text = text.strip()
    if not native:
        if style == 'comma':
            text = text.translate(str.maketrans('.,', ',.'))
        if re.fullmatch(r'-?[1-9][0-9]{0,2}(,[0-9]{3})+(\.[0-9]+)?', text):
            text = text.replace(',', '')
    try:
        return -money(text[1:]) if text.startswith('-') else money(text)
    except ValueError:
        raise Invalid(FORMAT) from None


def _scope(doc, workspace):
    fields = {}
    for role, value, loc in doc.fields:
        if role == 'reference':
            continue
        if role in fields:
            previous, source = fields[role]
            if previous != value or role in CONTROLS:
                label = role.replace('_', ' ')
                raise Mismatch(role, f'Check the {label} at {source} and {loc}. Ask the issuer for one consistent statement.')
        fields[role] = value, loc
    require({'currency', *CONTROLS} <= fields.keys() and ('invoice' in fields or 'internal' in fields),
            'Include the invoice number, currency, subtotal, opening balance, payments and amount due.')
    require(fields['currency'][0] in SUPPORTED, 'Use one supported currency code.')
    if workspace is not None and 'workspace' in fields:
        require(fields['workspace'][0] == workspace, 'Check the authorized workspace.')
    for key in ('issued','due_date','start','end'):
        if key in fields:
            try:
                require(date.fromisoformat(fields[key][0]).isoformat() == fields[key][0], 'Use ISO dates.')
            except ValueError:
                raise Invalid('Check the statement dates. Use YYYY-MM-DD.') from None
    if 'start' in fields and 'end' in fields:
        require(fields['start'][0] <= fields['end'][0], 'Check service dates.')
    require(0 < len(doc.lines) <= 100000, 'Include all itemized charges, up to 100,000 lines.')
    seen = set()
    for row in doc.lines:
        require({'amount','qty','rate','description'} <= row.keys(),
                'Include quantity, unit price, description and amount on each line.')
        if 'line' in row:
            require(row['line'][0] not in seen, 'Check repeated line identifiers before combining charges.')
            seen.add(row['line'][0])
    return fields


def _show(n, code):
    whole, _, fraction = display(abs(n)).partition('.')
    places = 0 if code in ZERO else 3 if code in THREE else 2
    fraction = fraction.ljust(places, '0')
    return f"{code} {'−' if n < 0 else ''}{int(whole):,}" + ('.' + fraction if fraction else '')


def _read(doc, fields, style):
    code = fields['currency'][0]
    subtotal, prior, paid, due = [_number(fields[k][0], style) for k in CONTROLS]
    rows = []
    for i, row in enumerate(doc.lines):
        if i % 128 == 0:
            checkpoint()
        qty, rate, amount = [_number(row[k][0], style) for k in ('qty','rate','amount')]
        basis = row.get('basis', ('1',))[0]
        require(basis in ('1','1000','1000000'), 'Confirm the number of units covered by each price.')
        rows.append((qty, rate, amount, int(basis)))
    disputes = {(name, _number(raw, style)) for name, raw, _ in doc.disputes}
    return subtotal, prior, paid, due, rows, disputes


def _check(doc, fields, values):
    subtotal, prior, paid, due, rows, disputes = values
    code = fields['currency'][0]

    def show(n):
        return _show(n, code)

    notes = []
    matches = {}
    for i, (qty, rate, amount, basis) in enumerate(rows):
        if i % 128 == 0:
            checkpoint()
        row = doc.lines[i]
        loc = row['amount'][1]
        product, remainder = divmod(qty * rate, basis * SCALE)
        require(not remainder, f'{loc}. Ask the issuer how this line was rounded.')
        equation = f'{display(qty)} × {show(rate)}' + (f' per {basis}' if basis != 1 else '')
        if amount != product:
            direction = 'higher' if amount > product else 'lower'
            raise Mismatch('product', f'{loc}. {equation} gives {show(product)}. '
                           f'The printed {show(amount)} is {show(abs(amount-product))} {direction}. '
                           'Ask the issuer to verify the line price.')
        if i < 100:
            notes.append(f'{loc} · {equation} = {show(amount)}')
        key = (row['description'][0], amount)
        if key in disputes:
            require(key not in matches, 'Ask for a unique line reference for each dispute.')
            matches[key] = loc
    require(matches.keys() == disputes, 'Match each dispute to one signed line amount and description.')
    require(paid >= 0, 'Confirm whether this payment is a reversal.')
    for role, actual, printed in [('subtotal', sum(r[2] for r in rows), subtotal),
                                  ('payable', subtotal + prior - paid, due)]:
        if actual != printed:
            direction = 'higher' if printed > actual else 'lower'
            raise Mismatch(role, f'{fields[role][1]}. The printed {role} is {show(abs(actual-printed))} '
                           f'{direction} than the calculated {show(actual)}. Ask for a corrected statement.')
    if len(rows) > 100:
        notes.append(f'Showing the first 100 of {len(rows):,} checked lines.')
    for key, loc in matches.items():
        notes.insert(0, f'{loc} · {show(key[1])} disputed. Already counted once.')
    notes.extend(f'{loc} · dispute annotation only' for _,_,loc in doc.disputes[:100])
    notes.extend(f'{fields[k][1]} · {label}' for k,label in zip(CONTROLS,LABELS))
    return notes


def review(doc, choices, item, workspace):
    fields = _scope(doc, workspace)
    code = fields['currency'][0]
    readings = {}
    for style in ('dot','comma'):
        try:
            readings[style] = _read(doc, fields, style)
        except Invalid:
            continue
    require(readings, FORMAT)
    style = choices.get('numbers')
    ambiguous = len(readings) == 2 and readings['dot'] != readings['comma']
    if ambiguous and not style:
        options = []
        for k, values in readings.items():
            _check(doc, fields, values)
            options.append(dict(value=k, label='Decimal point' if k == 'dot' else 'Decimal comma',
                                detail=f'{_show(values[0],code)} charged · {_show(values[3],code)} due'))
        raise Question('numbers','Which decimal mark does this invoice use?', options,
                       'Both readings add up. Check a known price before choosing.')
    style = style or next(iter(readings))
    require(style in readings, FORMAT)
    values = readings[style]
    notes = _check(doc, fields, values)
    subtotal, prior, paid, due, rows, disputes = values
    item.update(role='Invoice', notes=notes)
    if ambiguous:
        notes.insert(0, 'Decimal convention confirmed for this file only.')
    detail = f'{_show(subtotal,code)} in new charges. The lines and balance add up.'
    if disputes:
        amounts = ', '.join(_show(value,code) for _,value in sorted(disputes))
        detail += f' Disputed and already included — {amounts}. Confirm with the issuer before paying.'
    result = dict(title=_show(due,code), caption='due on the statement · Arithmetic checked',
                  detail=detail, total=display(subtotal), due=display(due), currency=code,
                  due_authority='printed and checked', reconciled=True, contested=bool(disputes),
                  bridge=[dict(label=label,amount=_show(amount,code))
                          for label,amount in zip(LABELS,(subtotal,prior,-paid,due))],
                  facts=['The balance is a statement amount. Payment is not authorized.'])
    if 'start' in fields and 'end' in fields:
        result.update(from_date=fields['start'][0], to_date=fields['end'][0])
    return result
