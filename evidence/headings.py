"""Locate billing headers and verify page structure without interpreting amounts.

The decoder has already validated every cell. Work on a copy and retain physical
row and column coordinates. A nonempty note list marks a structural interpretation
which must not authorize an operational join or a previously saved choice.
"""
from itertools import zip_longest
import re

from . import charges as c, export_profiles, operational, tables


# Closed spelling variants only. In particular, a qualifier on a monetary
# field is never removed to force a match on "amount" or "cost".
_NAMES = {
    'lineid': ('line reference', 'linereference', 'entry id', 'entryid', 'ligne',
               'ligne id', 'posición', 'línea', 'position', 'line identifier', 'id ligne', 'id de línea', 'zeilen id'),
    'invoiceid': ('statement id', 'statementid', 'facture', 'factura', 'beleg', 'invoice identifier', 'billing document id', 'id de facture', 'id de factura'),
    'invoicenumber': ('invoice no', 'numéro de facture', 'número de factura', 'rechnungsnummer'),
    'servicedate': ('date of service', 'service day', 'date de service', 'fecha de servicio', 'leistungsdatum'),
    'postingdate': ('date posted', 'date de comptabilisation', 'fecha de contabilización', 'buchungsdatum'),
    'servicemonth': ('month of service', 'mois de service', 'mes de servicio', 'leistungsmonat'),
    'entity': ('legal entity', 'legalentity', 'entité juridique', 'entidad legal'),
    'project': ('project code', 'projectcode', 'project name', 'projectname', 'projet', 'proyecto', 'projekt'),
    'linetype': ('entry type', 'entrytype', 'transactiontype', 'item type', 'itemtype', 'typ', 'transaction type', 'record type', 'row type', 'line category', 'line item type',
                 'type de ligne', 'tipo de línea', 'tipo', 'zeilentyp', 'buchungsart'),
    'description': ('descripción', 'libellé', 'beschreibung'),
    'status': ('invoice status', 'invoicestatus', 'statement status', 'billing status', 'état', 'estado', 'statut'),
    'currency': ('curr', 'iso currency', 'iso currency code', 'currency iso code',
                 'devise', 'moneda', 'divisa', 'währung'),
    'amount': ('amt', 'importe', 'monto', 'montant', 'betrag'),
    'lineamount': ('line value', 'item amount', 'line item amount', 'montant de la ligne'),
    'billedamount': ('amount billed', 'billed total', 'total billed', 'billed charges',
                     'montant facturé', 'importe facturado', 'rechnungsbetrag'),
    'netamount': ('net charge', 'net charges', 'net total', 'montant net', 'importe neto', 'nettobetrag'),
    'grossamount': ('gross charge', 'gross charges', 'montant brut', 'importe bruto', 'bruttobetrag'),
    'cost': ('coût', 'costo', 'coste', 'kosten'),
    'netcost': ('coût net', 'costo neto', 'nettokosten'),
    'listprice': ('prix catalogue', 'precio de lista', 'listenpreis'),
    'amountpaid': ('paid amount', 'montant payé', 'importe pagado', 'bezahlter betrag'),
    'amountdue': ('balance due', 'outstanding balance', 'montant dû', 'importe adeudado'),
}
_ALIASES = {name: role for role, names in _NAMES.items() for name in names}
_LABELS = {
    'service': ('leistung', 'servicio', 'prestation', 'cargo'),
    'tax': ('tva', 'taxe', 'impuesto', 'iva', 'steuer', 'mwst'),
    'credit': ('avoir', 'crédit', 'abono', 'crédito', 'gutschrift'),
    'discount': ('remise', 'descuento', 'rabatt'),
    'total': ('total de la facture', 'total factura', 'total de factura', 'gesamt', 'gesamtsumme', 'gesamtbetrag'),
    'subtotal': ('sous total', 'zwischensumme'),
    'previous balance': ('solde précédent', 'saldo anterior'),
    'payment': ('paiement', 'pago', 'zahlung'),
    'amount due': ('montant dû', 'importe adeudado', 'total a pagar', 'zahlbetrag'),
}
_LABEL = {name: role for role, names in _LABELS.items() for name in names}
_GROUPS = {'reference', 'details', 'identifiers', 'values', 'amounts', 'usage', 'dimensions',
           'measures', 'metadata', 'billing details', 'line details'}
_CONTEXT = set(c.ID + c.KIND + c.DATE + c.CURRENCY)
_PAIRS = _CONTEXT | set(c.END) | {'invoiceid', 'invoicenumber', 'projectid', 'accountid',
                                  'entityid', 'unitprice', 'unitrate', 'amountunit', 'costunit'}
_SECTION = re.compile(r'(project|department|team|provider|entity)[: ]+([\w][\w .-]{0,62})', re.I | re.ASCII)
_PAGE = re.compile(r'page ([0-9]{1,5})(?: (?:of|/) ([0-9]{1,5}))?', re.I | re.ASCII)
_UNITS = re.compile(r'\b(?:(?:usd?)?cents?|minor units?|thousands?|millions?|micros?|milliunits?|'
                    r'estimates?|estimated|projected|projection|forecast|budget|provisional|pro forma|draft|void|'
                    r'list prices?|planned|cancelled|canceled|usage credits?|paid|payment|balance|subtotal|total|amount|gross|net|rate)\b', re.I)
_NUMBER = re.compile(r'[+\-(]?[\d., \u00a0\u2009\u202f]+[-)]?')
_BLOCKED = {'annulé', 'annulée', 'anulado', 'anulada', 'storniert', 'pendiente', 'en attente',
            'ausstehend', 'estimé', 'estimado', 'geschätzt', 'brouillon', 'borrador', 'entwurf'}
_UNSUPPORTED = 'Check the headings and units above this table. Export one consistent billing section.'
_UNKNOWN_AMOUNT = re.compile(r'^(?:amt|cost|amount|charge|montant|importe|betrag)\b|'
                             r'\b(?:amount|cost|price|montant|importe|betrag)$')
_OTHER_FIELDS = {'costcenter', 'costcentre', 'costcenterid', 'costcentreid', 'unitcost', 'unitprice',
                 'chargetype', 'chargekind', 'chargeid', 'chargedate', 'chargeperiod', 'chargedescription',
                 'amountunit', 'amountunits', 'costunit', 'costunits', 'unitrate', 'amountscale', 'costscale'}


def _words(value):
    return ' '.join(value.lower().replace('_', ' ').replace('-', ' ').split())


def _rename(headers):
    fields = {c.key(h) for h in headers}
    aliases = dict(_ALIASES)
    if not fields.intersection(('account', 'accountid', 'billingaccountid')):
        aliases['account name'] = aliases['accountname'] = 'account'
    if 'invoiceid' in fields or 'invoicenumber' in fields:
        aliases.pop('statement id', None)
        aliases.pop('statementid', None)
    if not fields.intersection(c.KIND):
        aliases.update(dict.fromkeys(('line label', 'label', 'line description'), 'description'))
    return [aliases.get(_words(h), h) for h in headers]


def metadata_name(label):
    return _rename([label])[0]


def date_order(headers):
    # Only supported service columns carry a date-order convention.
    names, conventions = [], set()
    for header in headers:
        match = re.fullmatch(r'(.+?)\s*\((dd/mm/yyyy|dd[.]mm[.]yyyy|mm/dd/yyyy)\)', header.strip(), re.I)
        if match and c.key(_rename([match[1]])[0]) in c.DATE:
            names.append(match[1])
            conventions.add('dmy' if match[2].lower().startswith('dd') else 'mdy')
        else:
            names.append(header)
    c.require(len(conventions) <= 1, 'Check the date order across the service columns.')
    return names, next(iter(conventions), None)


def _billing(fields, amounts):
    return len(fields) >= 2 and amounts and (
        _CONTEXT.intersection(fields) or any(unit for _, unit in amounts.values()))


def _combine(top, lower):
    """Join vertical fragments only. A blank never copies its neighbor's basis."""
    if any(re.search(r'\d|[$€£¥¢%]', x) for x in (*top, *lower)):
        return None
    combined = []
    joined = False
    for a, b in zip_longest(top, lower, fillvalue=''):
        a, b = a.strip(), b.strip()
        if not a or _words(a) in _GROUPS:
            combined.append(b)
        elif not b and (c.key(a) in _PAIRS or c.key(a) in c.COST or _words(a) in _ALIASES):
            combined.append(a)
        elif not b:
            return None
        else:
            name = a + ' ' + b
            key = c.key(name)
            if key not in _PAIRS and not c.amounts([key]) and _words(name) not in _ALIASES:
                return None
            joined = True
            combined.append(name)
    if joined or all(not x.strip() or _words(x) in _GROUPS for x in top):
        return _rename(combined)


def _prefix(sheet, amounts):
    """A title cannot hide a different unit, control or monetary table."""
    for row, cells in sheet:
        line = ' '.join(cells)
        label = c.key(cells[0])
        numeric = any(_NUMBER.fullmatch(x.strip()) for x in cells)
        if (_UNITS.search(_words(line)) or any(x in line for x in '$€£¥¢%')
                or any(x.upper() in c.SUPPORTED for x in re.findall(r'\b[a-zA-Z]{3}\b', line))
                or (numeric and label not in ('invoiceid', 'invoicenumber', 'accountid', 'page'))
                or (len(cells) > 2 and any(i < len(cells) and cells[i].strip() for i in amounts))):
            raise tables.Invalid(f'Row {row}. ' + _UNSUPPORTED)


def _check_columns(headers, fields, amounts):
    """Do not resolve a competition by dropping an unfamiliar monetary basis."""
    for i, (heading, field) in enumerate(zip(headers, fields)):
        if i in amounts or field in _OTHER_FIELDS:
            continue
        if _UNKNOWN_AMOUNT.search(_words(heading)) or field in {
                'credit','creditsapplied','discount','tax','vat','fee','fees','rebate','adjustment',
                'payment','balance','previousbalance','amountdue','netdue','taxamount'}:
            raise tables.Invalid(f'Check the meaning and units of column {c.letter(i)} before adding charges.')


def _note(rows, what):
    location = 'row ' if len(rows) == 1 else 'rows '
    location += ', '.join(map(str, rows[:8]))
    if len(rows) > 8:
        location += f' and {len(rows) - 8:,} others'
    return f'{what} · {location}.'


def _body(data, first, originals, fields, notes, named):
    output, pages, divisions, translations = [], [], [], []
    kind = c.first(fields, c.KIND)
    unlabeled = [i for i, key in enumerate(fields) if not key]
    other_labels = [i for i, key in enumerate(fields) if key in c.KIND and i != kind]
    status = c.first(fields, ['status'])
    page, expected = 1, None
    for _, cells in data[:first-len(originals)]:
        if not any(cells[1:]) and (m := _PAGE.fullmatch(cells[0].strip())):
            c.require(int(m[1]) == 1, 'Include the first page of this table.')
            expected = int(m[2]) if m[2] else None
    section = None
    matched = True
    words = {}
    pos, checkpoint = first, 0
    while pos < len(data):
        if pos >= checkpoint:
            tables.checkpoint()
            checkpoint = pos + 1024
        row, cells = data[pos]
        # Compare original cells, including punctuation and positions. A changed
        # column remains a record and must pass the normal row checks.
        single = cells[0].strip() if cells and not any(cells[1:]) else ''
        marker = _PAGE.fullmatch(single)
        start = pos + int(bool(marker))
        end = start + len(originals)
        if (len(originals) == 2 and start < len(data) and data[start][1] == originals[-1]):
            end = start + 1
        elif not (end <= len(data) and data[start][1] == originals[0] and
                  (len(originals) == 1 or data[start+1][1] == originals[1])):
            end = None
        if end is not None:
            c.require(output and end < len(data), f'Check the repeated header at row {row}.')
            page += 1
            if marker:
                count = int(marker[2]) if marker[2] else expected
                c.require(int(marker[1]) == page and expected in (None, count),
                          f'Check the page sequence at row {row}.')
                expected = count
            pages.extend(n for n, _ in data[pos:end])
            pos = end
            continue
        pos += 1
        marker = _SECTION.fullmatch(single) if not named else None
        if marker and marker[1].lower() in fields:
            c.require(matched and not re.search(r'\b(total|subtotal|balance|payment|due)\b',
                                              marker[2], re.I), f'Check the section at row {row}.')
            section = (fields.index(marker[1].lower()), marker[2])
            matched = False
            divisions.append(row)
            continue
        label = cells[kind].strip() if kind is not None and kind < len(cells) else ''
        if not named:
            for i in unlabeled:
                if i < len(cells) and _NUMBER.fullmatch(cells[i].strip()):
                    raise tables.Invalid(f'Identify the numbers in column {c.letter(i)} before adding charges.')
            state = cells[status] if status is not None and status < len(cells) else ''
            word = words.get(label)
            if word is None:
                word = _words(label)
                if len(words) < 128 and len(label) <= 64:
                    words[label] = word
            c.require(word not in _BLOCKED and (not state or _words(state) not in _BLOCKED),
                      f'Row {row} may be provisional or canceled. Export final charges only.')
            if word in _LABEL:
                cells = cells.copy()
                cells[kind] = label = _LABEL[word]
                translations.append(row)
            for i in other_labels:
                if i < len(cells) and _LABEL.get(_words(cells[i])) in c.SUMMARY:
                    raise tables.Invalid(f'Check the competing summary labels on row {row}.')
        if section and c.kind(label, None) not in c.SUMMARY:
            index, value = section
            c.require(index < len(cells) and cells[index].strip() == value,
                      f'Row {row} differs from its section. Check the group on each line.')
            matched = True
        output.append(data[pos-1] if cells is data[pos-1][1] else (row, cells))
    c.require(matched, 'Include the detail rows for the last section.')
    c.require(expected in (None, page), 'Include every page of this table.')
    for rows, what in ((pages, 'Excluded repeated page headings'),
                       (divisions, 'Matched section headings to detail'),
                       (translations, 'Translated line categories')):
        if rows:
            notes.append(_note(rows, what))
    return output


def prepare(sheet):
    """Return a billing sheet and public notes, keeping the original coordinates."""
    for pos, (row, cells) in enumerate(sheet[:25]):
        fields = [c.key(h) for h in cells]
        named = export_profiles.detect([h.strip() for h in cells])
        op = operational.role(fields)
        if op in ('deployment', 'routing', 'quality'):
            return sheet, []
        simple, order = date_order(cells)
        headers = cells if named else _rename(simple)
        last = pos
        if not named and pos + 2 < len(sheet) and sheet[pos+1][0] == row + 1:
            pair = _combine(cells, sheet[pos+1][1])
            if pair:
                keys = [c.key(h) for h in pair]
                if _billing(keys, c.amounts(keys)):
                    headers, last = pair, pos + 1
        keys = [c.key(h) for h in headers]
        amounts = c.amounts(keys)
        if not named and not _billing(keys, amounts):
            if op:
                return sheet, []
            continue
        _prefix(sheet[:pos], amounts)
        notes = []
        if order and not named:
            notes.append('Header date convention · ' + ('day first' if order=='dmy' else 'month first'))
        if last != pos:
            notes.append(f'Read headings together on rows {row} and {sheet[last][0]}.')
        elif headers != cells:
            changed = [c.letter(i) for i, (a, b) in enumerate(zip(headers, cells)) if a != b]
            notes.append('Recognized alternative headings in ' + ', '.join(changed) + '.')
        if not named:
            c.require(not export_profiles.detect([s.strip() for s in headers]), _UNSUPPORTED)
            _check_columns(headers, keys, amounts)
        originals = [h for _, h in sheet[pos:last+1]]
        data = _body(sheet, last+1, originals, keys, notes, named)
        if notes:
            return sheet[:pos] + [(sheet[last][0], headers)] + data, notes
        return sheet, []
    return sheet, []
