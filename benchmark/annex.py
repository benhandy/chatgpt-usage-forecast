"""Fictional project invoice independently authored by the custodian.

Two project annexes printed in inverse order around a statement summary.
Project checks are deliberately downstream of each annex. The cover is a
check, never a third set of contributing charges.
"""
from decimal import Decimal
from ledger import fact
from workbook import workbook

MODES = ('billed credit scoped due mismatch duplicate missing lines list mixed '
         'scoped billed due credit mismatch lines cents fractional mixed billed '
         'missing duplicate due credit billed').split()
DESIGN = ('Project annexes', 'xlsx', 'service + signed amount by project',
          'B detail, summary, A detail')


def signature():
    return dict(transport='xlsx', fields=sorted('date id invoice project role currency amount'.split()),
                conventions=sorted(['project annexes', 'vertical controls', 'inverted order']))


def case(index):
    return fact('final', 48, index, MODES[index])


def render(c):
    mode = c['mode']
    name = 'project-annexes.xlsx'
    evidence = []

    def add(rows, sheet, cells, role, **info):
        rows.append(cells)
        evidence.append(dict(file=name, sheet=sheet, row=len(rows), role=role, **info))

    def number(value):
        if value == '':
            return None
        return int(Decimal(value) * 100) if mode == 'cents' else Decimal(value)

    def annex(project):
        sheet = f'Cost center {project}'
        rows = []
        add(rows, sheet, [c['org'], 'Hosting services', 'Cost center ' + project], 'title')
        amount = 'Amount (USD cents)' if mode == 'cents' else 'Amount'
        header = ['Service date', 'Line ID', 'Invoice number', 'Project', 'Line type',
                  'Currency', amount, 'Reference']
        if mode == 'list':
            header.append('List price')
        add(rows, sheet, header, 'header')
        for n, r in enumerate(c['rows']):
            if r['project'] != project:
                continue
            row = [r['date'], r['id'], r['statement'], project, r['role'],
                   r['currency'], number(r['amount']), c['marker']]
            if mode == 'list':
                row.append(number(r['alt']))
            add(rows, sheet, row, r['role'], ledger_index=n, column='G',
                units='cents' if mode == 'cents' else 'major',
                treatment='unresolved' if mode in ('duplicate', 'missing', 'mixed') else 'signed')
        if mode == 'scoped':
            add(rows, sheet, ['', '', c['invoice'], project, 'Project subtotal', c['currency'],
                              number(c['subtotals'][project])], 'check', column='G')
        return rows

    tabs = {'Cost center B': annex('B')}
    if c['printed'] is not None:
        sheet = 'Statement'
        rows = []
        add(rows, sheet, ['Invoice number', c['invoice']], 'statement')
        add(rows, sheet, ['Service month', c['month']], 'period')
        add(rows, sheet, ['Currency', c['currency']], 'currency')
        add(rows, sheet, ['Invoice total', number(c['printed'])], 'check', column='B')
        if mode == 'due':
            add(rows, sheet, ['Unpaid prior balance', number(c['opening'])], 'prior', column='B')
            add(rows, sheet, ['Payment applied to prior balance', number(c['payment'])],
                'prior-payment', column='B')
            add(rows, sheet, ['Amount due', number(c['due'])], 'due', column='B')
        tabs[sheet] = rows
    tabs['Cost center A'] = annex('A')
    return [(name, workbook(tabs))], evidence
