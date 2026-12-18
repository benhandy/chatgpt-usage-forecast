import json
import unittest

from evidence import bill_events, tables


def decode(rows):
    return bill_events.normalize(list(tables._records(json.dumps(rows), depth=8)))


HEADER = dict(invoice_id='private', currency='USD')
ITEM = dict(invoice_id='private', description='Sensitive', amount='7')
TOTAL = dict(subtotal='7', amount_due='7')
DUE = dict(invoice_id='private', type='amount_due', amount='7')


class BillEventsTest(unittest.TestCase):
    def test_preserve_event_locations(self):
        rows = [dict(DUE, record='balance'), dict(ITEM, record='line'), dict(HEADER, record='invoice')]
        for source, path in ((rows, 'Record 1'), (dict(batch='private', records=rows), 'Record 1.records[0]'),
                             (dict(invoice=HEADER, ledger=[DUE, dict(ITEM, record='charge')]), 'Record 1.ledger[0]'),
                             (dict(statement=HEADER, events=[DUE, dict(type='line', data=ITEM)]), 'Record 1.events[0]')):
            events = decode(source)
            self.assertIn((dict(invoice_id='private', amount_due='7'), path, 'totals',
                           dict(amount_due=path + '.amount')), events)
            for _, location, _, overrides in events:
                self.assertNotIn('private', location + str(overrides))

    def test_wrappers(self):
        for rows, path in (
                ([dict(charge=ITEM), dict(totals=TOTAL), dict(invoice=HEADER)], 'Record 1.charge'),
                ([dict(category=k, payload=v) for k,v in
                  [('line',ITEM), ('summary',TOTAL), ('header',HEADER)]], 'Record 1.payload'),
                ([dict(section=k, content=v) for k,v in
                  [('lines',[ITEM]), ('totals',TOTAL), ('header',HEADER)]], 'Record 1.content[0]')):
            events = decode(rows)
            expected = dict(ITEM, record='charge') if 'charge' in rows[0] else ITEM
            self.assertEqual(events[0][:2], (expected, path))
            self.assertEqual([e[2] for e in events[1:]], ['totals','header'])

    def test_no_implicit_links_or_extra_payloads(self):
        for bad in (dict(ITEM, invoice_id='another'), dict(amount='7'), dict(ITEM, type='summary')):
            with self.assertRaises(tables.Invalid):
                decode([dict(invoice=HEADER), dict(charge=bad), dict(totals=TOTAL)])
        for extra in (dict(header=HEADER), dict(DUE, invoice_id='other'), dict(DUE, type='secret'),
                      dict(DUE, hidden='secret'), dict(type='line',data=ITEM,amount='7')):
            with self.assertRaises(tables.Invalid):
                decode(dict(statement=HEADER, events=[DUE, extra]))

    def test_leave_ordinary_records_alone(self):
        self.assertIsNone(decode([HEADER, ITEM, TOTAL]))
        self.assertIsNone(decode(dict(header=HEADER, items=[ITEM], totals=TOTAL)))
