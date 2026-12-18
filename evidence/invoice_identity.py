"""Direct, scoped invoice references. No graph traversal or matching by amount."""
import re

from . import charges as c, headings
from .tables import CONTROL


PAIR = {'invoiceid', 'invoicenumber'}
_REQUIRED = {'issuer', 'account', 'currency', 'revision'}
_OPTIONAL = {'entity', 'workspace'}
_EXTERNAL = _REQUIRED | {'period', 'invoice_id', 'invoice_number', 'provenance'}
_MISSING = 'Supply a record linking the invoice ID and printed number for the same issuer, account, revision and month.'


class Conflict(c.Invalid):
    """A contradiction is distinct from a missing bridge or an unreadable input."""


class MissingLink(c.Invalid):
    """An independent detail sum can still be shown when a check is unbound."""
    def __init__(self, message, *, review=False):
        super().__init__(message)
        self.review = review


def validate(records):
    """Accept only direct operator assertions with unique, non-reused endpoints."""
    invalid = 'Supply a scoped invoice reference table with provenance and distinct, complete keys.'
    c.require(type(records) is list and 1 <= len(records) <= 64, invalid)
    ids, numbers = set(), set()
    for row in records:
        c.require(type(row) is dict and _EXTERNAL <= row.keys() <= _EXTERNAL | _OPTIONAL
                  and all(type(x) is str and 0 < len(x) <= 256 and x == x.strip()
                          and not CONTROL.search(x) and x.isprintable() for x in row.values())
                  and re.fullmatch('[0-9]{4}-(0[1-9]|1[012])', row['period'])
                  and not row['period'].startswith('0000') and row['currency'] in c.SUPPORTED, invalid)
        ref, printed = row['invoice_id'], row['invoice_number']
        # The two keys in one explicit binding can look identical. A second
        # row may never reuse either endpoint, even in reverse or in another month.
        c.require(ref not in ids and ref not in numbers and printed not in ids and printed not in numbers,
                  'The invoice reference table reuses a key. Supply distinct direct pairs for this scope.')
        ids.add(ref)
        numbers.add(printed)


def _scope(facts):
    scope = {key: facts[key] for key in _REQUIRED | _OPTIONAL if key in facts}
    scope['period'] = facts.get('billingmonth', facts.get('period'))
    return scope


def resolve(left, right, crosswalk, *, local=None):
    """Check both endpoints; no asserted association can overrule a conflict."""
    a, b = left.keys() & set(c.INVOICE), right.keys() & set(c.INVOICE)
    shared = a & b
    if any(left[k] != right[k] for k in shared):
        raise Conflict('The invoice identifier differs between sheets. Check the original statement.')
    if not a or not b or (not shared and a | b != PAIR):
        raise MissingLink('The sheets use different invoice references. Include the same invoice identifier on both.')
    if crosswalk is None and local is None and shared:
        key = ('invoice ID' if 'invoiceid' in shared else
               'invoice number' if 'invoicenumber' in shared else 'invoice reference')
        return f'Summary matched by {key} and currency to one invoice.'
    c.require(a and b and a | b == PAIR, 'The mapping needs both an invoice ID and a printed invoice number.')
    facts = left | right
    scope = _scope(left)
    complete = (_REQUIRED <= scope.keys() and scope['period'] and scope == _scope(right)
                and bool(left.keys() & right.keys() & {'period', 'billingmonth'})
                and left.keys() - a == right.keys() - b
                and left.keys() - a <= scope.keys() | {'billingmonth', 'documenttype','invoicetype'})
    if not crosswalk and local is None:
        raise MissingLink(_MISSING, review=bool(complete))
    c.require(complete, 'The reference needs the same issuer, account, currency, revision and period on both sheets.')
    expected = dict(scope, invoice_id=facts['invoiceid'], invoice_number=facts['invoicenumber'])
    if local is not None:
        index, row, record, basis = local
        if record != expected or (basis and basis not in left):
            raise Conflict(f'The reference on sheet {index}, row {row} conflicts with the invoice scope or identifier.')
    if crosswalk is not None:
        for i, row in enumerate(crosswalk, 1):
            if {k:v for k,v in row.items() if k != 'provenance'} == expected:
                return (f'Operator reference row {i} links the invoice ID and number for this scope. '
                        'This mapping is operator supplied.')
        if any(record['invoice_id'] == expected['invoice_id'] or
               record['invoice_number'] == expected['invoice_number'] for record in crosswalk):
            raise Conflict('The operator reference does not match the invoice identifiers and scope. Check the revision and month.')
        raise c.Invalid('The operator reference lacks this invoice. Supply a record covering both identifiers.')
    return f'Sheet {index}, row {row} links both identifiers within the workbook. No external verification.'


def binding(index, sheet):
    """A single explicit two-key document record is local evidence only."""
    fields = [c.key(headings.metadata_name(v)) for v in sheet[0][1]]
    if not PAIR <= set(fields):
        return
    invalid = f'Check the reference table on sheet {index}. Supply a single scoped invoice ID and number.'
    names = dict(invoiceid='invoice_id', invoicenumber='invoice_number', billingmonth='period',
                 billingperiod='period', servicemonth='period')
    keys = [names.get(k, k) for k in fields]
    c.require(len(sheet) == 2 and len(keys) == len(set(keys)) == len(sheet[1][1])
              and _EXTERNAL - {'provenance'} <= set(keys) <= (_EXTERNAL - {'provenance'}) | _OPTIONAL,
              invalid)
    data = dict(zip(keys, sheet[1][1]))
    c.require(all(v and v.strip() == v for v in data.values()), invalid)
    basis = ('billingmonth' if set(fields) & {'billingperiod','billingmonth'} else
             'period' if 'servicemonth' in fields else None)
    return index, sheet[1][0], data, basis


def columns(fields, rows, notes):
    """One statement may leave the unused key column entirely empty.

    For mixed keys require a direct pair on a charge or current charges
    record, with invariant complete scope and no competing identifiers.
    """
    message = 'Use one invoice per table and include a record linking the ID and number.'
    c.require(all(fields.count(k) == 1 for k in PAIR), message)
    left, right = fields.index('invoiceid'), fields.index('invoicenumber')
    keys = set()
    mixed, anchor = False, None
    kind = c.first(fields,c.KIND)
    for i, (row, cells) in enumerate(rows):
        if i % 1024 == 0:
            c.checkpoint()
        pair = [cells[k] if k < len(cells) else '' for k in (left, right)]
        c.require(any(pair) and all(x == x.strip() for x in pair), message)
        keys.update(k for k, value in zip((left,right),pair) if value)
        if all(pair):
            if kind is not None and kind < len(cells):
                role = c.kind(cells[kind],None)
                if role not in c.SUMMARY or role == 'total':
                    anchor = row
        else:
            mixed = True
    if len(keys) == 1:
        unused = right if left in keys else left
        fields = fields.copy()
        fields[unused] = 'emptyinvoicekey'
        notes.append(f'Column {c.letter(unused)} has no invoice keys. Used the other identifier only.')
    elif mixed:
        c.require(anchor is not None, message)
        indexes = []
        for variants in (('issuer','issuerid'), ('account','accountid','accountnumber'),
                         ('revision','version'), c.MONTH, c.CURRENCY):
            matches = [i for i, key in enumerate(fields) if key in variants]
            c.require(len(matches) == 1, message)
            indexes.extend(matches)
        for idx in indexes:
            c.require(len({cells[idx] if idx < len(cells) else '' for _, cells in rows}) == 1
                      and rows[0][1][idx].strip(), message)
        direct = next(cells for row, cells in rows if row == anchor)
        bound = []
        for row, cells in rows:
            copy = list(cells)
            for k in (left,right):
                c.require(k < len(copy) and copy[k] in ('', direct[k]),message)
                copy[k] = direct[k]
            bound.append((row,copy))
        notes.append(f'Row {anchor} links both invoice keys for this issuer, account, revision, month and currency.')
        rows = bound
    return fields, rows
