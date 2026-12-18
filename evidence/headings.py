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
    'lineid': ('line key', 'invoice line key', 'line ref', 'line ref.', 'line reference', 'id de ligne', 'id riga', 'id da linha', 'positions id', 'linereference', 'entry id', 'entryid', 'ligne',
               'ligne id', 'posición', 'línea', 'position', 'line identifier', 'id ligne', 'id de línea', 'zeilen id'),
    'invoice': ('facture', 'factura', 'rechnung', 'fattura', 'fatura'),
    'invoiceid': ('invoice identifier', 'internal invoice id', 'invoice internal id',
                  'id facture', 'id de facture', 'id de factura', 'id da fatura', 'id fattura', 'rechnungs id'),
    'invoicenumber': ('invoice no', 'invoice no.', 'invoiceno', 'invoice nbr', 'invoice #', 'printed invoice number',
                      'n° de facture', 'nº de facture', 'nº de factura', 'numéro de facture', 'número de factura', 'rechnungsnummer',
                      'numero fattura', 'número da fatura'),
    'issuer': ('rechnungssteller', 'anbieter', 'invoice issuer', 'issued by', 'billed by', 'issuing entity', 'émetteur', 'emisor', 'aussteller', 'emittente', 'emitente'),
    'entity': ('legal entity', 'legalentity', 'entité juridique', 'entidad legal'),
    'billedentity': ('bill to entity', 'entité facturée', 'entidad facturada'),
    'revision': ('rev', 'invoice revision', 'révision', 'revisión', 'revisione', 'revisão'),
    'account': ('acct', 'compte', 'cuenta', 'konto', 'conta', 'conto'),
    'accountid': ('account identifier', 'id du compte', 'id de cuenta', 'konto id', 'id da conta'),
    'accountnumber': ('account #', 'account no', 'account no.', 'numéro de compte', 'número de cuenta', 'kontonummer'),
    'billingmonth': ('bill month', 'mese di fatturazione', 'mês de faturação', 'mês de faturamento', 'periodo de facturación', 'abrechnungszeitraum', 'month billed', 'invoicing month', 'month of billing', 'mois de facturation', 'mes de facturación', 'abrechnungsmonat'),
    'servicedate': ('date of service', 'service day', 'date de service', 'fecha de servicio', 'leistungsdatum',
                    'data do serviço', 'data del servizio'),
    'postingdate': ('date posted', 'date de comptabilisation', 'fecha de contabilización', 'buchungsdatum'),
    'servicemonth': ('month of service', 'mois de service', 'mes de servicio', 'leistungsmonat',
                     'mês do serviço', 'mese del servizio'),
    'project': ('project code', 'projectcode', 'project name', 'projectname', 'projet', 'proyecto', 'projekt'),
    'linetype': ('entry class', 'entryclass', 'posting type', 'postingtype', 'txn type', 'txntype',
                 'charge class', 'chargeclass', 'entry type', 'entrytype', 'transactiontype', 'item type', 'itemtype', 'typ', 'transaction type', 'record kind', 'record type', 'row type', 'line category', 'line item type',
                 'type de ligne', 'tipo de línea', 'tipo de linha', 'tipo di riga', 'tipo', 'zeilentyp', 'buchungsart', 'art'),
    'description': ('details', 'item description', 'service description', 'descripción', 'libellé', 'beschreibung'),
    'status': ('invoice status', 'invoicestatus', 'statement status', 'billing status', 'état', 'estado', 'statut'),
    'currency': ('curr', 'iso currency', 'iso currency code', 'currency iso code',
                 'devise', 'moneda', 'divisa', 'währung', 'moeda', 'valuta'),
    'amount': ('signed amount', 'signedamount', 'posted amount', 'monetary amount', 'amt', 'importe', 'monto', 'montant', 'betrag', 'importo', 'montante', 'valor'),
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
_SCALES = {
    'cents': ('cents', 'in cents', 'centimes', 'en centimes', 'céntimos', 'en céntimos',
              'centavos', 'em centavos', 'centesimi', 'in centesimi', 'in cent'),
    'minorunits': ('minor units', 'in minor units', 'unités mineures', 'unidades menores'),
}


def _add_scales():
    for name in ('amount', 'line amount', 'net amount', 'cost', 'billed cost', *_NAMES['amount']):
        role = _ALIASES.get(name, c.key(name))
        for scale, terms in _SCALES.items():
            for term in terms:
                if c.key(f'{name} {term}') != role + scale:
                    _ALIASES[f'{name} {term}'] = _ALIASES[f'{name} ({term})'] = role + scale


_add_scales()
_LABELS = {
    'service': ('leistung', 'servicio', 'prestation', 'cargo', 'serviço', 'servizio'),
    'tax': ('tva', 'taxe', 'impuesto', 'iva', 'steuer', 'mwst', 'imposto', 'imposta'),
    'credit': ('avoir', 'crédit', 'abono', 'crédito', 'gutschrift', 'nota di credito', 'nota de crédito'),
    'discount': ('remise', 'descuento', 'rabatt', 'sconto', 'desconto'),
    'total': ('total de la facture', 'total factura', 'total de factura', 'gesamt', 'gesamtsumme',
              'gesamtbetrag', 'totale fattura', 'total da fatura', 'total de la factura'),
    'subtotal': ('sous total', 'zwischensumme', 'subtotale'),
    'previous balance': ('solde précédent', 'saldo anterior', 'saldo precedente', 'vorheriger saldo'),
    'payment': ('paiement', 'pago', 'zahlung', 'pagamento'),
    'amount due': ('montant dû', 'importe adeudado', 'total a pagar', 'zahlbetrag', 'importo dovuto'),
}
_LABEL = {name: role for role, names in _LABELS.items() for name in names}
_GROUPS = {'reference', 'details', 'identifiers', 'values', 'amounts', 'usage', 'dimensions',
           'entries', 'references', 'invoice summary', 'measures', 'metadata', 'billing details', 'line details'}
_CONTEXT = set(c.ID + c.KIND + c.DATE + c.CURRENCY)
_PAIRS = (_CONTEXT | set(c.END + c.INVOICE + c.DIMENSIONS) | c.INVOICE_ACCOUNT | c.ENTITY_KEYS |
          {'unitprice', 'unitrate', 'amountunit', 'costunit', 'issuer', 'issuerid', 'memo',
           'note', 'notes', 'originalinvoiceid', 'originalinvoicenumber', 'documenttype'})
_SECTION = re.compile(r'(project|department|team|provider|entity)[: ]+([\w][\w .-]{0,62})', re.I | re.ASCII)
_PAGE = re.compile(r'page ([0-9]{1,5})(?: (?:of|/) ([0-9]{1,5}))?', re.I | re.ASCII)
_UNITS = re.compile(r'\b(?:(?:usd?)?cents?|minor units?|thousands?|millions?|micros?|milliunits?|'
                    r'centimes?|centavos?|centesimi|céntimos?|unités mineures|unidades menores|'
                    r'milliers|migliaia|miles de|milhares|tausend|millones|milioni|milhões|millionen|'
                    r'estimates?|estimated|projected|projection|forecast|budget|provisional|pro forma|draft|void|'
                    r'list prices?|planned|cancelled|canceled|usage credits?|paid|payment|balance|subtotal|total|amount|gross|net|rate)\b', re.I)
_NUMBER = re.compile(r'[+\-(]?[\d., \u00a0\u2009\u202f]+[-)]?')
_BLOCKED = {'annulé', 'annulée', 'anulado', 'anulada', 'storniert', 'pendiente', 'en attente',
            'ausstehend', 'estimé', 'estimado', 'geschätzt', 'brouillon', 'borrador', 'entwurf'}
_UNSUPPORTED = 'Check the headings and units above this table. Export one consistent billing section.'
_UNKNOWN_AMOUNT = re.compile(r'^(?:amt|cost|amount|charge|montant|importe|betrag|montante|monto|importo)\b|'
                             r'\b(?:amount|cost|price|montant|importe|betrag|montante|monto|importo)$')
_OTHER_FIELDS = {'costcenter', 'costcentre', 'costcenterid', 'costcentreid', 'unitcost', 'unitprice',
                 'chargetype', 'chargekind', 'chargeid', 'chargedate', 'chargeperiod', 'chargedescription',
                 'amountunit', 'amountunits', 'costunit', 'costunits', 'unitrate', 'amountscale', 'costscale'}


def _words(value):
    return ' '.join(value.lower().replace('_', ' ').replace('-', ' ').split())


def _rename(headers, multi=False):
    fields = {c.key(h) for h in headers}
    aliases = {}
    # Row ID can only stand for the charge key when the invoice has
    # no independent line identifier or operational period binding.
    if not fields.intersection(c.ID + c.END) and fields.intersection({'rowid'}):
        aliases.update({'rowid':'lineid','row id':'lineid'})
    if not multi and not fields.intersection(('account', 'accountid', 'billingaccountid')):
        aliases['account name'] = aliases['accountname'] = 'account'
    if not multi and not fields.intersection(c.INVOICE):
        # Legacy standalone ledgers group by their own document field. These
        # labels cannot establish the namespace of a different table.
        aliases.update(dict.fromkeys(('statement id', 'statementid', 'billing document id', 'beleg'), 'invoiceid'))
    if not fields.intersection(c.KIND):
        aliases.update(dict.fromkeys(('line label', 'label', 'line description'), 'description'))
    return [aliases.get(name) or _ALIASES.get(name, original)
            for name, original in zip(map(_words, headers), headers)]


def metadata_name(label):
    return _rename([label], multi=True)[0]


def category_name(label):
    return _LABEL.get(_words(label), label)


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


def _combine(rows, multi):
    """Only combine vertical fragments. Never propagate a unit horizontally."""
    if any(re.search(r'\d|[$€£¥¢%]', x) for row in rows for x in row):
        return None
    combined, joined = [], set()
    for column in zip_longest(*rows, fillvalue=''):
        parts = [(i, value.strip()) for i, value in enumerate(column) if value.strip()
                 and (i == len(rows)-1 or _words(value) not in _GROUPS)]
        name = ' '.join(value for _, value in parts)
        if parts and parts[0][0] != len(rows)-1:
            key = c.key(metadata_name(name))
            if key not in _PAIRS and not c.amounts([key]):
                return None
            if len(parts) > 1:
                joined.update(i for i, _ in parts)
        combined.append(name)
    if all(i in joined or all(not x.strip() or _words(x) in _GROUPS for x in row)
           for i, row in enumerate(rows[:-1])) and (not joined or len(rows)-1 in joined):
        return _rename(combined, multi)


_TAB_TITLE = re.compile(r'(account balance|payment processing|payment services|payment gateway)'
                        r'(?: [1-9]| 1[0-6])?', re.I | re.ASCII)


def _tab_caption(sheet, last, keys):
    """Permit an exact XLSX tab caption only above a complete, typed table."""
    if not getattr(sheet, 'title_echo', False) or not last:
        return False
    title = _TAB_TITLE.fullmatch(sheet[0][1][0])
    kind = c.first(keys, c.KIND)
    if (not title or kind is None or not set(keys).intersection(c.INVOICE)
            or not set(keys).intersection(c.CURRENCY)):
        return False
    if title[1].lower() != 'account balance':
        return c.first(keys, c.ID) is not None
    # A balance title is only descriptive over a closed set of controls.
    if not 1 <= len(sheet)-last-1 <= 6:
        return False
    kinds = [c.kind(category_name(cells[kind]), None)
             for _, cells in sheet[last+1:] if kind < len(cells)]
    return (len(kinds) == len(sheet)-last-1 and kinds.count('total') == 1
            and set(kinds) <= c.SUMMARY - {'subtotal'})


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
        if i in amounts or field in _OTHER_FIELDS or field in {
                'feeincludedinamount','feesincludedinamount','taxincludedinamount',
                'invoicetotal','totalinvoiced'}:
            continue
        if (_UNKNOWN_AMOUNT.search(_words(heading)) or re.search(
                r'\b(?:fees?|tax|surcharge|adjustments?|discounts?|rebates?)\b', _words(heading))
                or field in {
                'credit','creditsapplied','discount','tax','vat','fee','fees','rebate','adjustment',
                'payment','balance','previousbalance','amountdue','netdue','taxamount'}):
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
        if (len(originals) > 1 and start < len(data) and data[start][1] == originals[-1]):
            end = start + 1
        elif not (end <= len(data) and data[start][1] == originals[0] and
                  all(data[start+i][1] == h for i, h in enumerate(originals[1:], 1))):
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


def _repeated_total(fields, amounts, data, notes):
    """Turn a repeated, exact control into one check, preserving the printed cell."""
    controls = [i for i, name in enumerate(fields) if name in ('invoicetotal','totalinvoiced')]
    if not controls:
        return data
    invalid = 'Check the repeated invoice total. Use one invoice, currency and printed amount.'
    invoice, currency, kind = (c.first(fields, names) for names in (c.INVOICE, c.CURRENCY, c.KIND))
    c.require(data and len(controls) == len(amounts) == 1 and None not in (invoice, currency, kind)
              and next(iter(amounts.values())) in (('amount', ''), ('lineamount', ''), ('billedamount', ''))
              and not set(fields) & {'unit','amountunit','moneyunit','currencyunit','units'}, invalid)
    col = controls[0]
    first = data[0][1]
    for row, cells in data:
        c.require(len(cells) == len(fields) and all(cells[i] and cells[i] == first[i]
                  for i in (invoice, currency, col)) and c.kind(cells[kind], None) not in c.SUMMARY, invalid)
    control = [''] * len(fields)
    control[invoice], control[currency] = first[invoice], first[currency]
    control[kind], control[next(iter(amounts))] = 'Invoice total', first[col]
    notes.append(f'Invoice total in {c.letter(col)}{data[0][0]} checked once across {len(data)} lines.')
    return data + [(data[0][0], control)]


def prepare(sheet, *, multi=False):
    """Return a billing sheet and public notes, keeping the original coordinates."""
    for pos, (row, cells) in enumerate(sheet[:25]):
        fields = [c.key(h) for h in cells]
        named = export_profiles.detect([h.strip() for h in cells])
        op = operational.role(fields)
        if op in ('deployment', 'routing', 'quality'):
            return sheet, []
        simple, order = date_order(cells)
        headers = cells if named else _rename(simple, multi)
        last = pos
        if not named:
            for depth in (3, 2):
                if pos + depth >= len(sheet) or sheet[pos+depth-1][0] != row + depth - 1:
                    continue
                pair = _combine([s for _, s in sheet[pos:pos+depth]], multi)
                if not pair:
                    continue
                keys = [c.key(h) for h in pair]
                if _billing(keys, c.amounts(keys)):
                    headers, last = pair, pos + depth - 1
                    break
        keys = [c.key(h) for h in headers]
        amounts = c.amounts(keys)
        if not named and not _billing(keys, amounts):
            if op:
                return sheet, []
            continue
        notes = []
        caption = pos > 0 and _tab_caption(sheet, last, keys)
        _prefix(sheet[int(caption):pos], amounts)
        if caption:
            notes.append('Row 1 repeats the worksheet title.')
        if order and not named:
            notes.append('Header date convention · ' + ('day first' if order=='dmy' else 'month first'))
        if last != pos:
            notes.append(f'Read headings together on rows {row} through {sheet[last][0]}.')
        elif headers != cells:
            changed = [c.letter(i) for i, (a, b) in enumerate(zip(headers, cells)) if a != b]
            notes.append('Recognized alternative headings in ' + ', '.join(changed) + '.')
        if not named:
            c.require(not export_profiles.detect([s.strip() for s in headers]), _UNSUPPORTED)
            _check_columns(headers, keys, amounts)
        originals = [h for _, h in sheet[pos:last+1]]
        data = _body(sheet, last+1, originals, keys, notes, named)
        if not named:
            data = _repeated_total(keys, amounts, data, notes)
            if set(keys) & {'feeincludedinamount','feesincludedinamount','taxincludedinamount'}:
                notes.append('The heading says this component is already included. It adds no separate charge.')
        if notes:
            return sheet[:pos] + [(sheet[last][0], headers)] + data, notes
        return sheet, []
    return sheet, []
