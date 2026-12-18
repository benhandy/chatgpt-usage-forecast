"""Join an explicit statement summary to detail without promoting it to a charge."""
from . import charges as c
from .charges import require


def section(entry):
    _, sheet, (offset, fields, role, profile, cols) = entry
    if role != 'invoice' or profile:
        return role
    idx = c.first(fields, c.KIND)
    if idx is None:
        return 'detail'
    # Inspect at most a small control table. A regular invoice may include
    # its own closing rows, so a single recognized footer proves nothing.
    rows = sheet[offset + 1:]
    if len(rows) > 32:
        return 'detail'
    try:
        labels = {c.kind(cells[idx], None) for _,cells in rows if idx < len(cells)}
    except c.Invalid:
        return 'detail'
    if labels and labels <= c.SUMMARY and labels & {'total','amount due'}:
        return 'summary'
    return 'detail'


def _single(entry, index):
    _,sheet,(offset,fields,*_) = entry
    values = {cells[index].strip() if index < len(cells) else '' for _,cells in sheet[offset+1:]}
    require(len(values) == 1 and '' not in values,
            'Include a consistent invoice ID, period and currency on both sheets.')
    return values.pop()


def partitions(entries):
    """Stitch only disjoint partitions of one explicitly identified invoice."""
    details = [e for e in entries if section(e)=='detail']
    if len(details)<2 or len(details)!=sum(section(e)!='summary' for e in entries):
        return entries, []
    index,first,match = details[0]
    off,keys = match[:2]
    if not {'invoiceid','lineid','project'} <= set(keys):
        return entries, []
    if any(m[1] != keys for _,_,m in details):
        return entries, []
    groups, identifiers, ids, rows = set(),set(),set(),[]
    dims = [k for k in ('invoiceid','entity','legalentity','entityid','account','accountid',
                        'billingaccountid','workspace','revision','version') if k in keys]
    for idx,sheet,m in details:
        values = sheet[m[0]+1:]
        here = set()
        for number, cells in values:
            item = dict(zip(keys,cells))
            if not all(item.get(k,'').strip() for k in ('lineid','project',*dims)):
                return entries, []
            ids.add(tuple(item[k] for k in dims))
            if len(ids)>1:
                return entries, []
            key = item['lineid']
            require(key not in identifiers, 'A line ID repeats across sheets. Check for overlapping exports.')
            identifiers.add(key)
            here.add(item['project'])
            rows.append((f'{number} on sheet {idx}',cells))
        require(not here & groups, 'Some sheets cover the same project. Separate overlapping reports.')
        groups.update(here)
    joined = (index, first[:off+1]+rows, match)
    return [joined]+[e for e in entries if section(e)=='summary'], [idx for idx,_,_ in details]


def linked(entries):
    if len(entries) != 2 or {section(e) for e in entries} != {'summary','detail'}:
        return None
    detail, summary = sorted(entries, key=section)
    a,b = detail[2][1],summary[2][1]
    ids = set(a) & set(b) & {'invoiceid','invoicenumber'}
    if not ids:
        if set(b) != {'metric','currency','amount'} or 'invoiceid' not in a:
            return None
        # A workbook-level control has no independent account key. It can
        # check one document, never several bills or a separate attachment.
        for k in ('invoiceid','accountid','account','entity','legalentity','revision','version'):
            if k in a:
                _,sheet,(off,fields,*_) = detail
                values = {r[a.index(k)].strip() for _,r in sheet[off+1:] if len(r)>a.index(k)}
                require(len(values-{''})==1, 'Separate invoices or revisions before checking a workbook total.')
        return detail,summary
    # Narrow, explicit correspondence only. Do not stitch on amount, date,
    # filename, company name, project or row position.
    for options in (('invoiceid','invoicenumber'), ('period','month','servicemonth'), c.CURRENCY):
        names = (set(a) | set(b)) & set(options)
        require(len(names)==1 and names <= set(a) & set(b),
                'Use the same invoice, period and currency fields on both sheets.')
        k = names.pop()
        require(_single(detail,a.index(k)) == _single(summary,b.index(k)),
                'The invoice, period or currency differs between sheets. Check the export.')
    for k in ('account','accountid','billingaccountid','entity','entityid','workspace','revision'):
        if k in a or k in b:
            require(k in a and k in b and _single(detail,a.index(k)) == _single(summary,b.index(k)),
                    'The scope differs between these sheets. Separate the statements.')
    return detail, summary


def attach(ledger, entry, lines, notes):
    index, sheet, (offset, fields, role, profile, cols) = entry
    allowed = set(c.KIND+c.CURRENCY) | {'invoiceid','invoicenumber','period','month','servicemonth',
        'account','accountid','billingaccountid','entity','entityid','workspace','revision','amount'}
    require(len(fields)==len(set(fields)) and set(fields)<=allowed and
            len(set(fields)&set(c.KIND))==1 and len(cols)==1 and list(cols.values())==[('amount','')],
            'Use one signed amount column and one line type for the statement summary.')
    require(len(ledger['groups'])==1 and ledger['dated'] and ledger['low'].month==ledger['high'].month
            and ledger['low'].year==ledger['high'].year,
            'The sheets need one matching service month and currency.')
    code,g = next(iter(ledger['groups'].items()))
    require('account' not in g, 'Account entries appear on both sheets. Keep one summary.')
    cf = fields[c.first(fields,c.CURRENCY)]
    i,style,values = c.candidates(lines,fields,cols,cf,{})
    if 'metric' in fields:
        require(len(ledger['invoices']) == 1 and all(d.get('invoiceid') for d in ledger['rows']),
                'A workbook total needs one invoice ID across every charge.')
        basis = 'Workbook control for the only invoice. The summary carries no independent invoice ID.'
    else:
        basis = 'Summary matched by invoice ID, month and currency.'
    notes.append(f'Sheet {index} · header row {sheet[offset][0]} · amount {c.letter(i)} · ' + basis)
    controls = {}
    for (row,d),(currency,n) in zip(lines,values):
        k = d['type']
        require(currency==code and k in c.SUMMARY and k not in controls and k!='subtotal',
                f'Check the summary on sheet {index}, row {row}. Use one entry per balance or total.')
        controls[k] = (row,n)
    start = len(g['checks'])
    if 'total' in controls:
        row, n = controls.pop('total')
        g['statement'] = n
        g['checks'].append((row,'total',n,g['total']-n))
    if controls:
        g['account'] = controls
        c.settle(g,code,notes)
    ledger['control_locations'] = {i: f'Sheet {index} · row {row}'
                                   for i,(row,*_) in enumerate(g['checks'][start:],start)}
    for row,k,n,diff in g['checks'][start:]:
        notes.append(f'Row {row} · {k} {c.fmt(n,code)} excluded · ' +
                     (f'difference {c.fmt(diff,code)}' if diff else 'exact match'))
    ledger['joined'] = True
