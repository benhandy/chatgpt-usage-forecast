"""One itemized invoice per JSON envelope, array or record stream."""
import json
import unittest

from evidence.ordinary import review


def read(obj, stream=False):
    raw = '\n'.join(map(json.dumps, obj)) if stream else json.dumps(obj)
    return review([raw.encode()])[0]


HEADER = dict(invoiceId='INV-01', currencyCode='USD')
ITEM = dict(name='Private service', qty=2, unitPrice=2.25, lineTotal=4.5)
CLOSE = dict(net=4.5, tax=0.5, total=5, previousBalance=2, paid=1, balanceDue=6)


class StructuredTest(unittest.TestCase):
    def test_roles_in_envelopes_and_streams(self):
        for obj, stream in (
                (dict(invoice={**HEADER, 'lineItems':[ITEM], 'totals':CLOSE}), False),
                (dict(header=dict(number='INV-01', currency_code='USD'),
                      details=[dict(product='A', hours=2, hourly_rate=2.25, total=4.5)],
                      summary=CLOSE), False),
                ([HEADER, ITEM, CLOSE], True),
                ([dict(HEADER,type='header'), dict(ITEM,type='line'), dict(CLOSE,type='summary')], True)):
            view = read(obj, stream)
            self.assertTrue(view['ready'], view)
            self.assertEqual((view['total'], view['due']), ('5','6'))
            self.assertNotIn('Private service', str(view))

    def test_register_conserves_all_items_and_checks_every_control(self):
        first = dict(HEADER, item='Part', price=1.5, quantity=2, total=3,
                     subtotal=5.0, amountDue=5.0, lineId='001', account='A')
        last = dict(first, item='Service', price=2, quantity=1, total=2, lineId='002')
        for stream in (False, True):
            view = read([first,last], stream)
            self.assertTrue(view['ready'], view)
            self.assertEqual(view['total'], '5')
            for change in (dict(invoiceId='02'), dict(account='B'), dict(currencyCode='CAD'),
                           dict(lineId='001'), dict(total=3), dict(amountDue=4), dict(subtotal=4),
                           dict(amountDue='5.0'), dict(previousBalance=0), dict(unknown=0)):
                self.assertFalse(read([first, last | change], stream)['ready'], change)
            for extra in (dict(previousBalance=0, paid=0), dict(totalDue=5)):
                self.assertFalse(read([first | extra, last | extra], stream)['ready'])

    def test_no_unlabeled_money_or_nested_details_under_controls(self):
        bill = dict(HEADER, items=[ITEM], totals=CLOSE)
        for bad in (dict(items=[dict(ITEM, type='summary')]),
                    dict(items=[dict(ITEM, amount=4.5)]),
                    dict(items=[dict(ITEM, hours=2)]),
                    dict(items=[dict(ITEM, costCenter='private')]),
                    dict(totals=dict(CLOSE, details=[ITEM])),
                    dict(totals=dict(CLOSE, subtotal=4.5)),
                    dict(totals=dict(CLOSE, total=4.5)),
                    dict(extra=[dict(amount=0)])):
            self.assertFalse(read(bill | bad)['ready'], bad)

    def test_amount_only_and_incomplete_controls(self):
        bill = dict(HEADER, items=[dict(description='Parts', amount=2)], subtotal=2, amountDue=2)
        self.assertTrue(read(bill)['ready'])
        self.assertFalse(read(dict(bill, items=[dict(description='Parts', amount=2, qty=1)]))['ready'])
        del bill['amountDue']
        view = read(bill)
        self.assertFalse(view['ready'])
        self.assertIn('2.00', view['detail'])

    def test_incomplete_envelopes_do_not_complete_each_other(self):
        first = dict(HEADER, items=[ITEM])
        last = dict(HEADER, totals=CLOSE)
        self.assertFalse(read([dict(invoice=first), dict(invoice=last)])['ready'])
        extra = dict(ITEM, qty=1, unitPrice=0, lineTotal=0)
        self.assertFalse(read(dict(first, totals=CLOSE, lines=[extra]))['ready'])
        self.assertFalse(read([dict(first, totals=CLOSE), extra], stream=True)['ready'])

    def test_metadata_and_explicit_item_reference(self):
        item = dict(invoiceRef=dict(number='007'), lineDescription='Training',
                    billedQuantity=2, unitPrice=3, lineExtensionAmount=6)
        metadata = dict(statementNumber='007', currency='USD')
        totals = dict(itemSubtotal=6, taxAmount=1, grandTotal=7, outstandingAmount=7)
        for key in ('rows','entries','invoiceLines'):
            bill = dict(metadata=metadata, invoiceTotals=totals)
            bill[key] = [item]
            view = read(dict(statement=bill))
            self.assertTrue(view['ready'], view)
            self.assertEqual(view['due'], '7')
            for link in (dict(number='7'), dict(id='007'), dict(account='007'),
                         dict(number='007', hiddenCharge=3)):
                bill[key] = [dict(item, invoiceRef=link)]
                self.assertFalse(read(dict(statement=bill))['ready'])

    def test_out_of_order_singletons_and_unknown_roles(self):
        end = dict(CLOSE, kind='footer')
        row = dict(ITEM, recordKind='line_item', invoiceReference=dict(id='INV-01'))
        start = dict(HEADER, rowType='metadata')
        view = read([end, row, start], stream=True)
        self.assertTrue(view['ready'], view)
        for bad in (dict(row, recordKind='payment'), dict(row, type='charge'),
                    dict(row, recordKind='totals'), dict(row, invoiceReference=dict(id='INV-02'))):
            self.assertFalse(read([end,bad,start], stream=True)['ready'])

    def test_unsupported_field_location_is_private(self):
        bill = dict(metadata=HEADER, rows=[dict(ITEM, secretSurcharge='private_value')], totals=CLOSE)
        view = read(bill)
        self.assertFalse(view['ready'])
        self.assertIn('Record 1.rows[0], field 5', str(view))
        for hidden in ('secretSurcharge','private_value','Private service','INV-01'):
            self.assertNotIn(hidden, str(view))

class DisputeTest(unittest.TestCase):
    def test_full_dispute_requires_agreement(self):
        note = 'Item (Hosting, L2) fully disputed, included in amount due.'
        item = dict(line_id='L2', description='Hosting', amount='4', disputed=True)
        bill = dict(invoice_id='z', currency='USD', issued='2026-04-03', line_items=[item],
                    subtotal='4',amount_due='4',dispute_note=note)
        self.assertTrue(read(bill)['contested'])
        for bad in ('',note+' Excluded.',note.replace('L2','L3'),note.replace('fully','partly')):
            self.assertFalse(read(dict(bill,dispute_note=bad))['ready'])
        self.assertFalse(read(dict(bill,line_items=[dict(item,disputed=False)]))['ready'])

class PageTest(unittest.TestCase):
    def test_out_of_order_pages_require_complete_numbering_and_scope(self):
        a = dict(invoice_id='AA', page=1, header=dict(invoice_id='AA',currency='USD'),
                 lines=[dict(line_id='1',name='Seats',amount='2')])
        b = dict(invoice_id='AA', page=2, summary=dict(subtotal='5',amount_due='5'),
                 lines=[dict(line_id='2',name='Compute',amount='3')])
        self.assertEqual(read({'pages':[b,a]})['due'], '5')
        for pages in ([a], [b], [a,a,b], [a,dict(b,invoice_id='BB')], [a,dict(b,page=3)]):
            self.assertFalse(read({'pages':pages})['ready'])

    def test_nested_currency_needs_invoice_and_agreement(self):
        bill = dict(invoice_id='A',items=[dict(name='Seats',amount=dict(currency='USD',value=5))],
                    totals=dict(subtotal=dict(value='5',currency='USD'),amount_due='5'))
        self.assertEqual(read(dict(bill,currency='USD'))['due'],'5')
        self.assertFalse(read(dict(bill,currency='EUR'))['ready'])
        self.assertFalse(read(bill)['ready'])

class RoleTest(unittest.TestCase):
    def test_charge_semantics_survive_wrapping(self):
        header = dict(invoice_id='A', currency='USD')
        line = dict(invoice_id='A',description='Usage',amount=-5)
        close = dict(subtotal=-5,amount_due=-5)
        for rows in ([dict(invoice=header),dict(charge=line),dict(totals=close)],
                     dict(records=[dict(header,record='invoice'),dict(line,record='charge'),
                                   dict(close,record='summary')])):
            self.assertFalse(read(rows)['ready'])
        disputed = dict(Description='Usage',Amount=-5)
        self.assertFalse(read(dict(header,items=[dict(line,disputed=False)],
                                   disputed_item_included=disputed,**close))['ready'])
