import json
import unittest

from evidence import item_links, tables


def decode(obj):
    return item_links.normalize(list(tables._records(json.dumps(obj), depth=8)))


H = dict(invoice_id='secret', currency='USD')
S = dict(subtotal='11', amount_due='11')
P = [dict(item='hidden', service='Post', unit_price='2'), dict(item='A', service='Ink', unit_price='3')]
U = [dict(item='A', invoice_id='secret', units=1), dict(item='hidden', invoice_id='secret', units=4)]
A = [dict(item='A', invoice_id='secret', amount='3'), dict(item='hidden', invoice_id='secret', amount='8')]
BILL = dict(header=H, catalog=P, usage=U, amounts=A, summary=S)


def keyed(rows):
    return {r['item']:{k:v for k,v in r.items() if k != 'item'} for r in rows}


def table(rows):
    return dict(columns=list(rows[0]), rows=[list(r.values()) for r in rows])


class LinkTests(unittest.TestCase):
    def test_permuted_keys_preserve_independent_amount_source(self):
        stream = [dict(record=role, **row) for role, rows in
                  [('usage',U), ('summary',[S]), ('charge',A), ('catalog',P), ('invoice',[H])] for row in rows]
        for doc, loc in (
                (BILL, 'Record 1.amounts[1].amount'),
                (dict(invoice=H, price_book=keyed(P), measurements=U, amounts=keyed(A), **S),
                 'Record 1.amounts, member 2.amount'),
                (dict(statement=dict(H, activity=U, charges=A, **S), contracts=P), 'Record 1.statement.charges[1].amount'),
                ({k:table(v if isinstance(v,list) else [v]) for k,v in BILL.items()}, 'Record 1.amounts.rows[1][2]'),
                (stream, 'Record 5.amount')):
            items = [event for event in decode(doc) if event[2] == 'item']
            self.assertEqual(len(items), 2)
            row, path, _, origins = items[0]
            self.assertEqual((row['line_id'], row['quantity'], row['amount']), ('hidden','4','8'))
            self.assertEqual(origins['amount'], loc)
            self.assertNotIn('hidden', path + str(origins))

    def test_reject_missing_extra_duplicate_or_conflicting_rows(self):
        for change in (dict(header={}), dict(summary=dict(S, invoice_id='other')), dict(catalog=P[:1]),
                       dict(amounts=A+A), dict(usage=U[:1]+[dict(U[1], item='HIDDEN')]),
                       dict(amounts=[A[0],dict(A[1], invoice_id='other')]), dict(extra=0),
                       dict(catalog=[P[0],dict(P[1], adjustment='0')]), dict(consumption=U)):
            with self.assertRaises(tables.Invalid):
                decode(BILL | change)
        self.assertIsNone(decode(dict(invoice=H, charges=A)))
