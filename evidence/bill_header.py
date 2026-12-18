"""Lift an explicit invoice heading into a single, bounded detail table."""
from datetime import date
import re

from . import charges as c, headings


def _pairs(block):
    """Read key/value rows, a closed horizontal grid, or labeled statements."""
    def trim(row):
        row = list(row)
        while row and not row[-1]:
            row.pop()
        return row

    lines = [trim(cells) for _, cells in block]
    if len(lines) == 2 and len(lines[0]) >= 3 and len(lines[0]) == len(lines[1]):
        if all(c.key(headings.metadata_name(x)) for x in lines[0]):
            if c.key(headings.metadata_name(lines[0][1])) in c.INVOICE:
                yield from zip(*lines)
                return
    for line in lines:
        if len(line) == 1 and ': ' in line[0]:
            line = line[0].split(': ',1)
        c.require(len(line) in (2,4), 'Export the invoice heading as labeled pairs above the lines.')
        yield from zip(line[::2],line[1::2])


def expand(sheet):
    """Preserve every amount and original row. No propagation between sheets."""
    if len(sheet) < 4:
        return sheet, []
    # Fast exit for ordinary row-oriented tables.
    first = sheet[0][1][0].split(': ',1)[0]
    if c.key(headings.metadata_name(first)) not in ('issuer','supplier','invoiceid','invoicenumber'):
        return sheet, []
    if c.amounts([c.key(headings.metadata_name(word)) for word in sheet[0][1]]):
        return sheet, []
    for pos, (n, labels) in enumerate(sheet[2:12], 2):
        fields = [c.key(x) for x in headings._rename(labels)]
        if not (c.first(fields,c.ID) is not None and c.first(fields,c.KIND) is not None
                and c.amounts(fields) and not set(fields) & set(c.CURRENCY + c.INVOICE)):
            continue
        reason = 'Check the issuer, invoice, currency and service period above the line items.'
        facts = {}
        for label, value in _pairs(sheet[:pos]):
            key = c.key(headings.metadata_name(label))
            if key in ('billingperiod','serviceperiod'):
                key = 'window'
            if key == 'supplier':
                key = 'issuer'
            c.require(key in ('issuer','invoiceid','invoicenumber','window','currency','revision','accountnumber')
                      and key not in facts and value and value == value.strip(), reason)
            facts[key] = value
        c.require({'issuer','currency','window'} <= facts.keys() and
                  len(facts.keys() & set(c.INVOICE)) == 1 and facts['currency'] in c.SUPPORTED
                  and not (set(fields) & facts.keys()), reason)
        period = facts.pop('window')
        c.require(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2} to [0-9]{4}-[0-9]{2}-[0-9]{2}',period),reason)
        try:
            start, end = map(date.fromisoformat,period.split(' to '))
        except ValueError:
            raise c.Invalid(reason) from None
        c.require(start <= end, reason)
        dates = [i for i,k in enumerate(fields) if k in c.DATE]
        c.require(not dates or len(dates) == 1 and fields[dates[0]] == 'servicedate',reason)
        extra = list(facts.values())
        header = [(n, labels + list(facts))]
        typ = c.first(fields, c.KIND)
        ident = c.first(fields,c.ID)
        for j, (row, cells) in enumerate(sheet[pos+1:]):
            if not j % 1024:
                c.checkpoint()
            c.require(len(cells) == len(fields), f'Check the width of row {row}.')
            summary = c.kind(headings.category_name(cells[typ]),None) in c.SUMMARY
            c.require(bool(cells[ident]) != summary, f'Check the line identifier on row {row}.')
            for i in dates:
                if cells[i] or not summary:
                    day = c.day(cells[i],None,row)[0]
                    c.require(start <= day <= end, f'Row {row} falls outside the printed service period.')
            header.append((row,cells + extra))
        return header, [f'Rows above {n} supply the invoice scope and currency. '
                        f'The stated service period runs from {start} to {end}.']
    return sheet, []
