"""Choose between complete, explicitly separated bills without exporting IDs."""
from hashlib import sha256

from . import regions, settlement
from .charges import Invalid, Question, require


def _sections(sheets):
    """Only an explicit new invoice title after a break may split a table."""
    groups = []
    for sheet, rows in sheets:
        starts = []
        for i, (n, cells) in enumerate(rows[:24] if len(sheets) > 1 else rows):
            if len(cells) == 1 and cells[0].strip().casefold() == 'invoice':
                first = i - 1 if i and len(rows[i-1][1]) == 1 else i
                if first == 0 or (len(sheets) == 1 and rows[first][0] > rows[first-1][0]+1):
                    starts.append(first)
        if not starts or starts[0]:
            if not groups:
                return []
            groups[-1].append((sheet, rows))
            continue
        for i, start in enumerate(starts):
            end = starts[i+1] if i+1 < len(starts) else len(rows)
            groups.append([(sheet, rows[start:end])])
            require(len(groups) <= 6, 'Export up to six complete invoices for separate review.')
    return groups if len(groups) > 1 else []


def choose(sheets, raw, choices, item):
    groups = _sections(sheets)
    if not groups:
        return None
    options, results = [], {}
    invoices, accounts = set(), set()
    digest = sha256(raw).digest()
    count = 0
    for index, group in enumerate(groups):
        doc = regions.extract(group)
        require(doc is not None, 'Export each invoice separately with its own totals.')
        count += len(doc.lines)
        fields = {key: value.strip().casefold() for key, value, _ in doc.fields}
        invoice, account = fields.get('invoice'), fields.get('account')
        require(invoice and account and invoice not in invoices and account not in accounts,
                'Check the repeated invoice or account. Export each bill separately.')
        invoices.add(invoice)
        accounts.add(account)
        evidence = {}
        try:
            view = settlement.review(doc, {}, evidence, None)
        except (Invalid, Question):
            raise Invalid('One invoice needs a separate check. Export the bills individually.') from None
        sheet, rows = group[0]
        location = f'Sheet {sheet}, row {rows[0][0]}'
        token = sha256(digest + bytes([index])).hexdigest()[:15]
        options.append(dict(label=location, value=token, detail=view['title'] + ' due'))
        results[token] = view, evidence, location
    if 'invoice' not in choices:
        raise Question('invoice', 'Which invoice do you want to review?', options,
                       'These bills belong to different accounts. Choose the start of one bill. No amounts were combined.')
    require(choices['invoice'] in results, 'Choose an invoice from the current file.')
    view, evidence, location = results[choices['invoice']]
    item.update(evidence)
    item['notes'].insert(0, f'{location} selected. Other invoices are excluded.')
    view['detail'] += f' {location} only.'
    return 'statement', dict(count=count, view=view)
