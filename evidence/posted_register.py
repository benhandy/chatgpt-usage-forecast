"""One period of posted items with account controls in the same amount column."""
import re

from . import folio, tables
from .charges import require
from .regions import _location

_ROLES = folio._aliases(
    invoice='invoicenum', account='customerid', period='billingperiod',
    description='linedescription productdescription', amount='extendedamount',
    team='department team costcenter businessunit project',
    region='region location serviceregion', category='type linetype category itemtype chargetype')
_SCOPE = {'account', 'currency', 'period'}
_CONTROLS = {'subtotal', 'prior', 'paid', 'payable'}
_ADJUST = {'tax', 'discount', 'promotion'}
_CATEGORIES = {'service':'charge', 'charge':'charge', 'usage':'charge',
               'credit':'credit', 'discount':'credit', 'tax':'tax'}
_DISPUTE = re.compile(r'(.+) \(disputed, included in (?:total|amount due)\)', re.I)
_HINT = 'Keep one invoice and account per register. Include the period and currency on every row.'


def extract(sheets):
    if len(sheets) != 1 or len(sheets[0][1]) < 3:
        return None
    sheet, rows = sheets[0]
    headers = rows[0][1]
    roles = [_ROLES.get(folio.key(k)) or folio.column(k) for k in headers]
    schema = set(roles)
    if not (_SCOPE | {'description', 'amount','team'} <= schema and schema & {'invoice','internal'}):
        return None
    index = roles.index('description')
    if not any(index < len(cells) and folio.field(cells[index]) == 'payable' for _,cells in rows):
        return None
    require(folio.key(headers[roles.index('amount')]) in {
        'amount','linetotal','lineamount','extendedamount','extension','chargeamount'}, _HINT)
    require(len(roles) == len(schema) and schema <= _SCOPE | {
        'description','amount','qty','rate','line','team','region','invoice','internal','category'}, _HINT)
    require(('qty' in schema) == ('rate' in schema), _HINT)
    doc = folio.Document(register=True)
    controls = set()
    identity = _SCOPE | (schema & {'invoice','internal'})
    seen = set()
    for number, cells in rows[1:]:
        tables.checkpoint()
        issue = f'Row {number}. Check the row type, amount and item fields.'
        require(len(cells) <= len(roles), issue)
        row = {role:(value.strip(),_location(sheet,number,i))
               for i,(role,value) in enumerate(zip(roles,cells)) if value.strip()}
        require(identity | {'description','amount'} <= row.keys(), issue)
        require(re.fullmatch('[0-9]{4}-(0[1-9]|1[0-2])',row['period'][0]), _HINT)
        for k in sorted(identity):
            doc.fields.append((k,*row[k]))
        if 'line' in row:
            require(row['line'][0] not in seen, issue)
            seen.add(row['line'][0])
        text, loc = row['description']
        role = folio.field(text)
        category = folio.key(row.get('category', ('',))[0])
        require('category' not in schema or category, issue)
        value, source = row['amount']
        if value.startswith('(') and value.endswith(')'):
            value = '-' + value[1:-1]
            row['amount'] = value, source
        if role in _CONTROLS:
            require(not row.keys() & {'qty','rate','team','region'}, issue)
            allowed = {'paid':{'payment','paymentreceived'},'prior':{'openingbalance','previousbalance'}}
            require(not category or category in allowed.get(role, {'summary','total'}), issue)
            if role == 'paid':
                # Posted payments carry their ledger sign, unlike a
                # magnitude explicitly labeled as a subtraction.
                require(value.startswith('-') or re.fullmatch('0([.,]0+)?',value), issue)
                value = type(value)(value.removeprefix('-'))
            doc.fields.append((role,value,source))
            controls.add(role)
            continue
        require(not controls and ('line' not in schema or 'line' in row), issue)
        if match := _DISPUTE.fullmatch(text):
            text = match[1]
            role = folio.field(text)
            row['description'] = text, loc
            doc.disputes.append((text,value,loc))
        require(not role or role in _ADJUST, issue)
        require(not re.search(r'receipt|netamount|grossamount|previousinvoicenumber', folio.key(text)), issue)
        default = 'tax' if role == 'tax' else 'credit' if role in _ADJUST or folio.key(text).endswith(('discount','credit','refund')) else 'charge'
        kind = _CATEGORIES.get(category) if category else default
        require(kind and (not role or kind == default), issue)
        if kind == 'charge':
            require('team' in row and (('qty' in row) == ('rate' in row)), issue)
        else:
            require('qty' not in row and 'rate' not in row, issue)
        row['kind'] = kind, loc
        doc.lines.append(row)
    require('payable' in controls, _HINT)
    require(len({'qty' in row for row in doc.lines if row['kind'][0] == 'charge'}) == 1,
            'Keep quantities and prices consistent on all charge lines.')
    return doc
