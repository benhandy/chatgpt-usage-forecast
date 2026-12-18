"""Synthetic format-only tests for the preview reader. Does not run the importer."""
from score import assess


def check():
    base = dict(expected='lines', disposition='auto', total='12.45', currency='USD',
                mode='lines', rows=[], month='2025-06')
    preview = dict(title='$12.45', currency='USD', total='12.45', ready=True)
    for period in ('June 2025', 'Jun 6–9, 2025', 'Jun 6, 2025', '2025-06'):
        sample = dict(preview, caption=f'in imported lines · {period} · USD')
        assert assess(base, sample)[0]['useful']
    wrong = dict(preview, caption='in imported lines · Jul 6–9, 2025 · USD')
    assert 'wrong-period' in assess(base, wrong)[0]['issues']
    for direction, residual in (('above', '0.01'), ('below', '-0.01')):
        case = dict(base, mode='mismatch', disposition='disputed', expected='hold', residual=residual)
        failed = dict(preview, caption='in imported lines · Jun 6–9, 2025 · USD',
                      detail=f'Lines are $0.01 {direction} the printed total.', residual=residual)
        result = assess(case, failed)[0]
        assert result['gap'] and not result['issues'] and not result['definitive']
        for change in ({'reconciled': True}, {'caption': 'billed'}, {'detail': ''},
                       {'detail': failed['detail'].replace('0.01', '0.02')}):
            assert assess(case, {**failed, **change})[0]['issues']


if __name__ == '__main__':
    check()
    print('Checked exact and abbreviated periods and explicit printed differences.')
