"""Read one itemized document from bounded, decoded worksheet regions."""
from datetime import date
import re

from .charges import Invalid
from .folio import Document, column, field, key
from .tables import checkpoint

_CONTROLS = {'prior', 'paid', 'subtotal', 'payable'}
# Keep these labels local to itemized controls. Generic paid-to-date
# fields have no evidence of allocation to this particular invoice.
_SCOPED = {
    'subtotalbeforetax': 'pretax',
    'pretaxsubtotal': 'pretax',
    'totalincludingtax': 'tax_inclusive',
    'paymentappliedtothisinvoice': 'invoice_payment',
    'paymentsappliedtothisinvoice': 'invoice_payment',
    'paidonthisinvoice': 'invoice_payment',
    'amountpaidonthisinvoice': 'invoice_payment',
    'creditappliedtothisinvoice': 'invoice_credit',
    'creditsappliedtothisinvoice': 'invoice_credit',
    'creditappliedtoaccount': 'account_credit',
    'creditsappliedtoaccount': 'account_credit',
}
_MONEY = _CONTROLS | set(_SCOPED.values()) | {'billed', 'tax', 'promotion', 'shipping', 'discount'}
_DETAIL = {'description', 'line', 'qty', 'rate', 'basis', 'amount'}
_SCOPE = {'issuer', 'customer', 'invoice', 'account', 'internal', 'workspace', 'currency',
          'period', 'asset', 'reference'}
_LABELS = {('record type', 'label', 'value'), ('header', 'value'),
           ('account movement', 'value'), ('invoice particulars', 'entry'),
           ('field', 'value'), ('label', 'value')}
_TITLE = re.compile(r'(?:(?:[a-z]+ ){0,4}(?:invoice|billing)|master folio|'
                    r'usage details?|consumption|job details|months billed individually|invoice details|line items)', re.I)
_CAPTION = re.compile(r'[A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+){1,5}')
_BUSINESS = re.compile(r"(?:[a-z]+ ){1,5}(?:services|solutions|systems|industries|llc|inc|ltd|corp)\.?")
_UNSAFE = re.compile(r'draft|provisional|cancel|supersed|void|pro ?forma|estimate|'
                     r'budget|forecast|sample|example|previous|original|other|'
                     r'amend|revis|replace|credit|disput|cents|thousand|million|micro|'
                     r'partial|refund|revers|exclud|duplicate|paid|overdue|quote|hundred|'
                     r'amount|pending|balance|copy|fake|test |not |no |remit|for review|past due', re.I)
_RESERVED = re.compile(r'\b(?:invoice|subtotal|total|currency|tax|due|settlement|payment|'
                       r'discount|balance|account|amount|price|paid|charge|charges|remit|'
                       r'workspace|tenant|billing|customer|vendor|supplier|adjustment|'
                       r'copy|test|not|pending|memo|statement)\b', re.I)
_JOIN = 'Export one invoice with its own header, item table and settlement.'


def _control(label):
    # The same words in item headings denote line amounts.
    return _SCOPED.get(key(label)) or {'net': 'subtotal', 'netamount': 'subtotal', 'total': 'billed'}.get(key(label)) or field(label)


def interest(sheets):
    """Keep single flat exports on their existing path, even for very large tables."""
    roles = set()
    dated = False
    identity = False
    items = False
    closing = False
    scoped = False
    for _, rows in sheets:
        for _, cells in rows[:24]:
            keys = [field(v) for v in cells]
            # A dated work order itemizes independently priced services.
            # Other dated exports may include signed payments and fees.
            if any(key(v) == 'servicedate' for v in cells):
                labels = {key(v) for v in cells}
                dated |= ('workorder' not in labels or
                          not {'qty', 'rate', 'amount'} <= {column(v) for v in cells})
            if 'dispute' in keys:
                return True
            if len(cells) > 1 and (keys[0] or all(keys[1:])):
                roles.update(keys)
                headings = keys if all(keys) else keys[::2]
                if all(headings) and {'invoice', 'internal'}.intersection(headings):
                    identity = True
            if any(x.lower() in _METER for x in cells):
                roles.add('rate')
            if not all(keys):
                columns = {column(v) for v in cells}
                roles.update(columns)
                if 'amount' in columns and _header([v for _, v in _data(cells)]):
                    items = True
            if len(cells) >= 2 and _control(cells[0]) in _MONEY:
                closing = True
                scoped |= key(cells[0]) in _SCOPED
        # A long item table may precede all the closing controls.
        for _, cells in rows[-8:]:
            if cells:
                roles.add(field(cells[0]))
                if _control(cells[0]) in _MONEY:
                    closing = True
                    scoped |= key(cells[0]) in _SCOPED
    # Dated ledgers carry signed payments, fixed fees and service coverage.
    # Keep their existing authority and period checks in ordinary._section.
    if dated:
        return False
    # Invoice-only and partial balances need a separate identity, item
    # table and printed control, all on the same sheet.
    if len(sheets) == 1 and identity and items and closing and 'currency' in roles:
        return True
    if closing and {'invoice', 'internal'} & roles and scoped:
        return True
    return bool({'prior', 'paid', 'payable'} <= roles and
                ('rate' in roles or 'qty' in roles or {'issuer', 'customer'} <= roles))


def _location(sheet, row, index):
    name = ''
    n = index + 1
    while n:
        n, digit = divmod(n - 1, 26)
        name = chr(65 + digit) + name
    return f'Sheet {sheet} · row {row} · column {name}'


def _data(cells):
    return [(i, v.strip()) for i, v in enumerate(cells) if v.strip()]


# Only pair metered quantities with matching price units.
_METER = {'hours':'hourly rate', 'mins':'rate per minute', 'seconds':'rate per second',
          'days':'day rate', 'calls (thousands)':'per thousand', 'gpu count':'cost per gpu'}


# These describe the individual item, never a document-level account.
_ITEM_COLUMNS = {
    'itemcode': 'asset', 'productcode': 'asset', 'servicecode': 'asset',
    'chargedescription': 'description', 'productservice': 'description',
    'department': 'department', 'glaccount': 'gl_account', 'servicedate': 'service_date',
}


_ITEM_HINTS = {
    'usagedescription': 'description', 'servicename': 'description',
    'offering': 'description', 'chargedescription': 'description',
    'usagequantity': 'qty', 'quantityused': 'qty', 'unitsconsumed': 'qty',
    'consumed': 'qty', 'seatsorunits': 'qty',
    'effectiverate': 'rate', 'rateperunit': 'rate', 'unitcost': 'rate',
    'extendedamount': 'amount', 'lineamount': 'amount', 'billedamount': 'amount',
    'netamount': 'amount', 'linetotal': 'amount',
    'disputestatus': 'status', 'status': 'status',
    'chargetype': 'category', 'category': 'category', 'billingcategory': 'category',
    'department': 'department', 'costcenter': 'allocation',
    'project': 'allocation', 'team': 'allocation', 'allocation': 'allocation',
}


def _contextualize(cells, roles):
    # Ambiguous terms like "consumed" only make sense in a priced table.
    hints = [_ITEM_HINTS.get(key(v), role) for v, role in zip(cells, roles)]
    if {'description', 'qty', 'rate'} <= set(hints):
        for i, value in enumerate(cells):
            if key(value) in ('total', 'charge') and 'amount' not in hints:
                hints[i] = 'amount'
        if 'amount' in hints:
            roles[:] = hints


def _header(cells):
    roles = [_ITEM_COLUMNS.get(key(v)) or column(v) for v in cells]
    labels = [x.lower() for x in cells]
    for i, label in enumerate(labels):
        if label == 'name':
            roles[i] = 'description'
        elif label == 'hours' and 'rate' in labels:
            roles[i] = 'qty'
    if labels.count('sku') == 1 and roles.count('description') == 2:
        roles[labels.index('sku')] = 'asset'
    for unit, rate in _METER.items():
        if labels.count(unit) == labels.count(rate) == 1:
            roles[labels.index(unit)] = 'qty'
            roles[labels.index(rate)] = 'rate'
    if 'rate' in roles and 'qty' in roles and 'subtotal' in roles:
        roles[roles.index('subtotal')] = 'amount'
    _contextualize(cells, roles)
    if (set(roles) <= _DETAIL | _SCOPE | {'status', 'category', 'allocation', 'department', 'gl_account', 'service_date'} and len(roles) == len(set(roles))
            and 'amount' in roles and {'description', 'line'} & set(roles)):
        return roles
    return None


def _line(doc, entries):
    record = {}
    for role, value, loc in entries:
        if role == 'service_date':
            try:
                if date.fromisoformat(value).isoformat() != value:
                    raise ValueError
            except ValueError:
                raise Invalid(f'{loc}. Use YYYY-MM-DD for service dates.') from None
        if role in _SCOPE and role not in ('period','asset'):
            doc.fields.append((role, value, loc))
        record[role] = (value, loc)
    if 'category' in record:
        value, loc = record['category']
        if value.casefold() not in {'service', 'usage', 'subscription', 'charge'}:
            raise Invalid(f'{loc}. Confirm the item type before including it in charges.')
    if 'status' in record:
        value, loc = record['status']
        status = ' '.join(value.casefold().split())
        if status in {'disputed, included in amount due', 'disputed in full (included in total)',
                      'disputed (included in total)'}:
            amount = record['amount'][0]
            if 'line' in record:
                doc.dispute_ids.append((record['line'][0], amount, loc))
            else:
                doc.disputes.append((record['description'][0], amount, loc))
        elif status not in {'undisputed', 'not disputed'}:
            raise Invalid(f'{loc}. Confirm whether the charge is disputed and included in the total.')
    doc.lines.append(record)


def _vertical(doc, sheet, rows, offset):
    """A complete rectangular item matrix with named axes down the left."""
    matrix = {}
    indices = None
    for number, cells in rows[offset:offset + len(_DETAIL)]:
        data = _data(cells)
        role = column(data[0][1])
        if role not in _DETAIL or role in matrix:
            break
        cols = [i for i, _ in data[1:]]
        if not cols or indices is not None and cols != indices:
            break
        indices = cols
        matrix[role] = (number, cells)
    if not {'description', 'qty', 'rate', 'amount'} <= matrix.keys():
        return 0
    for i in indices:
        _line(doc, ((role, cells[i].strip(), _location(sheet, number, i))
                    for role, (number, cells) in matrix.items()))
    return len(matrix)


def _sheet(doc, sheet, rows):
    offset = 0
    active = None
    pending = False
    pages = []
    fields, lines = len(doc.fields), len(doc.lines)
    while offset < len(rows):
        if not offset % 128:
            checkpoint()
        number, cells = rows[offset]
        data = _data(cells)
        indices, values = zip(*data)
        labels = tuple(v.casefold() for v in values)
        first = labels[0]
        error = f'Check sheet {sheet}, row {number}. Label each field or align it with the item headings.'
        offset += 1

        if labels == ('disputed line id', 'disputed amount', 'status'):
            found = False
            while offset < len(rows):
                rn, row = rows[offset]
                parts = _data(row)
                if len(parts) != 3 or parts[2][1].lower() != 'disputed, included in amount due':
                    break
                if tuple(i for i,_ in parts) != indices:
                    raise Invalid(error)
                doc.dispute_ids.append((parts[0][1], parts[1][1], _location(sheet,rn,parts[1][0])))
                offset += 1
                found = True
            if not found or pending:
                raise Invalid(error)
            active = None
            continue
        if len(data) == 1 and (page := re.fullmatch(r'(?:page )?([0-9]{1,5}) of ([0-9]{1,5})', first)):
            if pending:
                raise Invalid(error)
            pages.append(tuple(map(int, page.groups())))
            active = None
            continue
        tagged = first == 'detail'
        roles = _header(values[int(tagged):])
        if not roles and not active and not tagged and offset < len(rows):
            # Split headings such as "Unit"/"price". Both rows must be
            # purely alphabetic and every combined column must be known.
            next_number, following = rows[offset]
            if (next_number == number + 1 and len(cells) == len(following)
                    and all(re.fullmatch('[a-zA-Z ]*', v) for v in cells + following)):
                combined = [f'{a} {b}'.strip() for a, b in zip(cells, following)]
                roles = _header(combined)
                if roles:
                    indices = tuple(range(len(combined)))
                    offset += 1
        if roles:
            if pending:
                raise Invalid(error)
            active = (indices, roles, tagged)
            pending = True
            continue
        # A control or multiple paired controls can have the same width
        # as a detail row. Keep every label and its original location.
        if active and len(data) % 2 == 0 and all(_control(v) for v in values[::2]):
            active = None
        if (active and indices == active[0] and (not active[2] or first == 'work')
                and any(ch.isdigit() for ch in values[active[1].index('amount') + int(active[2])])):
            # Distinguish a new metadata block from a row of the same width.
            if _control(first) in _CONTROLS | set(_SCOPED.values()) | {'dispute','billed'}:
                raise Invalid(error)
            _line(doc, ((role, value, _location(sheet, number, i))
                        for role, (i, value) in zip(active[1], data[int(active[2]):])))
            pending = False
            continue
        if pending:
            raise Invalid(error)
        active = None
        if len(data) == 3 and field(first) == 'invoice' and re.fullmatch('[A-Z]{3}', values[2]):
            for role, (i, value) in zip(('invoice','currency'), data[1:]):
                doc.fields.append((role, value, _location(sheet, number, i)))
            continue
        if len(data) == 2 and labels[1] in ('reseller statement', 'supplier statement'):
            doc.fields.append(('issuer', values[0], _location(sheet, number, data[0][0])))
            continue
        if labels in _LABELS:
            continue
        if len(data) == 1 and _TITLE.fullmatch(first) and not _UNSAFE.search(first):
            continue

        # Section titles must describe the immediately following structure.
        if len(data) == 1 and offset < len(rows):
            following = [v for _, v in _data(rows[offset][1])]
            if first in ('current charges', 'charge register') and _header(following):
                continue
            if first == 'settlement' and len(following) >= 2 and _control(following[0]) in _MONEY:
                continue
            if (offset == 1 and _CAPTION.fullmatch(values[0]) and not _UNSAFE.search(first)
                    and not _RESERVED.search(first) and len(following) == 1 and following[0].casefold() == 'invoice'):
                continue
        # A leading business caption is decorative, never evidence of an
        # issuer or an account. Limit it to the immediate invoice preamble.
        if (offset == 1 and len(data) == 1 and _BUSINESS.fullmatch(first)
                and not _UNSAFE.search(first) and not _RESERVED.search(first) and offset < len(rows)
                and field(_data(rows[offset][1])[0][1]) in ('invoice', 'internal')):
            continue
        if first in ('header', 'control') and len(data) == 3:
            data = data[1:]
        keys = [_control(v) for _, v in data]
        if keys[0] == 'dispute' and len(data) == 3:
            doc.disputes.append((data[1][1], data[2][1], _location(sheet, number, data[2][0])))
            continue
        if (len(set(keys)) > 1 and all(keys) and 'dispute' not in keys
                and offset < len(rows)):
            below, row = rows[offset]
            body = _data(row)
            if [i for i, _ in body] != [i for i, _ in data] or field(body[0][1]):
                raise Invalid(error)
            doc.fields.extend((role, v, _location(sheet, below, i))
                              for role, (i, v) in zip(keys, body))
            offset += 1
            continue
        if len(data) % 2 == 0 and all(keys[::2]) and 'dispute' not in keys[::2]:
            doc.fields.extend((role, v, _location(sheet, number, i))
                              for role, (i, v) in zip(keys[::2], data[1::2]))
            continue
        consumed = _vertical(doc, sheet, rows, offset - 1)
        if consumed:
            offset += consumed - 1
            continue
        raise Invalid(error)

    if pending:
        raise Invalid(_JOIN)
    if pages and any(pair != (i, len(pages)) for i, pair in enumerate(pages, 1)):
        raise Invalid('Include every numbered page once, in order.')
    roles = {role for role, _, _ in doc.fields[fields:]}
    return (len(doc.lines) > lines, bool(roles & {'invoice', 'internal'}), bool(roles & _MONEY))


def _receipts(doc, sheet, rows):
    """Linked payment detail is evidence for one control, never another charge."""
    if len(rows) < 3:
        return False
    header = tuple(key(v) for v in rows[1][1])
    if header not in {('receiptid','posted','paymentamount'), ('paymentid','posteddate','amount')}:
        return False
    identity = rows[0][1]
    if len(identity) != 2 or field(identity[0]) != 'invoice' or not identity[1].strip() or doc.receipts:
        raise Invalid(_JOIN)
    doc.fields.append(('invoice', identity[1].strip(), _location(sheet, rows[0][0], 1)))
    seen = set()
    for number, cells in rows[2:]:
        checkpoint()
        if len(cells) != 3 or not all(v.strip() for v in cells) or cells[0].strip() in seen:
            raise Invalid('Supply one amount per unique payment ID.')
        seen.add(cells[0].strip())
        try:
            valid = date.fromisoformat(cells[1]).isoformat() == cells[1]
        except ValueError:
            valid = False
        if not valid:
            raise Invalid('Use YYYY-MM-DD for payment dates.')
        doc.receipts.append((cells[2].strip(), _location(sheet, number, 2)))
    return True


def extract(sheets):
    """Each component may occupy its own sheet, but cannot have two owners."""
    if not interest(sheets):
        return None
    doc = Document()
    if len(sheets) == 1 and sheets[0][1]:
        index, rows = sheets[0]
        headers = rows[0][1]
        if _CONTROLS <= {field(v) for v in headers} and len(rows) > 1:
            def register():
                for rn, cells in rows[1:]:
                    if len(cells) > len(headers):
                        raise Invalid('Check the extra columns after the invoice headings.')
                    yield [(label, cells[i] if i < len(cells) else '', _location(index,rn,i))
                           for i,label in enumerate(headers)]
            result = wide(register())
            if result:
                return result
    # A second item schedule must carry its own explicit parent key.
    # Settlement checks exact identity equality before adding any money.
    components = []
    for sheet, rows in sheets:
        if not rows:
            continue
        if _receipts(doc, sheet, rows):
            components.append((False, True, False))
            continue
        parts = _sheet(doc, sheet, rows)
        if not any(parts):
            raise Invalid(_JOIN)
        components.append(parts)
    detail, owners, controls = map(sum, zip(*components))
    if any('status' in line for line in doc.lines):
        # A second annotation could contradict a row marked undisputed.
        marked = sum('status' in line and line['status'][0].casefold().startswith('disputed')
                     for line in doc.lines)
        if marked != len(doc.disputes) + len(doc.dispute_ids):
            raise Invalid('Check the dispute annotations against the item statuses.')
    names = {role for role, _, _ in doc.fields}
    if names.intersection(_SCOPED.values()):
        if len(components) != owners:
            raise Invalid(_JOIN)
        if 'tax' in names:
            for line in doc.lines:
                checkpoint()
                description, loc = line['description']
                if re.search(r'\b(?:tax|vat|gst|hst)\b', description, re.I):
                    raise Invalid(f'{loc}. Check whether this line already includes the separate tax.')
        if names & {'invoice_payment', 'invoice_credit'}:
            for _, rows in sheets:
                for _, cells in rows:
                    checkpoint()
                    if any(key(v) == 'closingbalance' for v in cells):
                        raise Invalid('Separate the account closing balance from this invoice.')
    if names & {'pretax', 'tax_inclusive'}:
        if 'tax' not in names or not names & {'billed', 'tax_inclusive'}:
            raise Invalid('Export the separate tax amount and the total including tax.')
        aliases = {'pretax': 'subtotal', 'tax_inclusive': 'billed'}
        doc.fields = [(aliases.get(k, k), value, loc) for k, value, loc in doc.fields]
    if controls > 1:
        raise Invalid(_JOIN)
    if owners > 1 or detail > 1 or doc.receipts:
        independent = sum(not lines and not closing for lines, _, closing in components)
        if (owners != len(components) or independent > int(bool(doc.receipts))
                or not controls or not detail):
            raise Invalid(_JOIN)
    if len({frozenset(line) for line in doc.lines}) > 1:
        raise Invalid('Check the line headings across all sections.')
    return doc


def wide(rows):
    """Recognize a flat register with settlement columns on exactly one line.

    Each input row is a list of (heading, value, location). Empty settlement
    cells on earlier rows are missing controls, never implied zero payments.
    """
    doc = Document()
    schema = None
    closed = False
    for row in rows:
        if not len(doc.lines) % 128:
            checkpoint()
        labels = [label for label, _, _ in row]
        roles = [column(label) for label in labels]
        if schema is None:
            if not _CONTROLS | {'qty', 'rate', 'amount'} <= set(roles):
                return None
            schema = set(labels)
        if (closed or set(labels) != schema or len(roles) != len(set(roles))
                or not {'currency', 'description'} <= set(roles)
                or not set(roles) <= _CONTROLS | _DETAIL | _SCOPE | {'issued', 'due_date'}):
            raise Invalid('Use one invoice with unique columns and a single closing balance on the last line.')
        line = {}
        controls = 0
        for role, (_, value, loc) in zip(roles, row):
            if role in _CONTROLS and not value.strip():
                continue
            if not value.strip():
                raise Invalid(f'{loc}. Include each item and its invoice details.')
            if role in _DETAIL:
                line[role] = value.strip(), loc
            elif role != 'asset':
                doc.fields.append((role, value.strip(), loc))
                controls += role in _CONTROLS
        if controls and controls != len(_CONTROLS):
            raise Invalid('Keep all settlement figures together on the last item.')
        closed = bool(controls)
        doc.lines.append(line)
    return doc if doc.lines else None
