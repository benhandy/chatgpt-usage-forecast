import unittest

from evidence import record_tables, tables


class RecordTablesTest(unittest.TestCase):
    def test_coordinates_and_types(self):
        amount = tables.Numeric('3.00')
        row = dict(extension=amount, disputed=False)
        cases = [
            ([row], 'lines[0]', {}),
            ([dict(pricing=dict(quantity='1', rate=amount, extension=amount), disputed=False)],
             'lines[0]', {'extension': 'lines[0].pricing.extension'}),
            ([[dict(field=k, value=v) for k, v in row.items()]],
             'lines[0]', {'extension': 'lines[0][0].value'}),
            (dict(columns=list(row), rows=[list(row.values())]),
             'lines.rows[0]', {'extension': 'lines.rows[0][0]'}),
            (dict(extension=[amount], disputed=[False]),
             'lines, row 1', {'extension': 'lines.extension[0]'}),
        ]
        for value, expected, coords in cases:
            (record, path, overrides), = record_tables.items(value, 'lines')
            self.assertEqual(path, expected)
            self.assertEqual(overrides | coords, overrides)
            self.assertIs(record['extension'], amount)
            self.assertIs(record['disputed'], False)

    def test_private_keys(self):
        source = {'private-number': dict(description='work', amount=2)}
        (row, path, overrides), = record_tables.items(source, 'lines')
        self.assertEqual(row['line_id'], 'private-number')
        self.assertNotIn('private-number', str((path, overrides)))
        self.assertNotIn('line_id', source['private-number'])

    def test_reject_whole_collection(self):
        for source in ([], {}, {'x': {}}, {'id': dict(lineId='id')},
                       dict(columns=['amount', 'Amount'], rows=[[1, 2]]),
                       dict(columns=['qty'], rows=[[1], [2, 3]]),
                       dict(columns=['qty'], rows=[[1]], extra=[]),
                       dict(description=['item'], amount=[1, 2]),
                       [[dict(field='unit_price', value=2), dict(field='Unit Price', value=1)]],
                       [[dict(field='amount', value=3, extra=False)]],
                       [dict(pricing=dict(rate=1))],
                       [dict(pricing=dict(quantity=1, rate=1, extension=1), rate=2)],
                       [dict(amount=1), dict(hidden=dict(amount=1))],
                       [dict(amount='=private')], {'@private': dict(amount=1)}):
            with self.subTest(source=source), self.assertRaises(tables.Invalid) as error:
                record_tables.items(source, 'lines')
            self.assertNotIn('private', str(error.exception))

    def test_nested_money(self):
        amount = tables.Numeric('2.50')
        price = dict(currency='USD', value=amount)
        charge = dict(currency='USD', amount='5')
        self.assertEqual(record_tables.money(price), ('USD', amount, 'value'))
        source = dict(rate=price, extension=charge, quantity='2')
        (row, _, paths), = record_tables.items([source], 'lines')
        self.assertIs(row['rate'], amount)
        self.assertEqual(row['currency'], 'USD')
        self.assertEqual(paths, dict(rate='lines[0].rate.value', currency='lines[0].rate.currency',
                                    extension='lines[0].extension.amount'))
        self.assertIs(source['rate'], price)
        for change in (dict(currency='EUR'), dict(extension=dict(charge, currency='CAD')),
                       dict(extension=dict(charge, value='5')), dict(quantity=charge),
                       dict(rate=dict(price, currency=[])), dict(rate=dict(price, value=False))):
            with self.assertRaises(tables.Invalid):
                record_tables.items([source | change], 'lines')

    def test_keyed_matrix(self):
        source = dict(columns=['line_id', 'amount'], entries={'private-id': ['private-id', '5']})
        (row, path, positions), = record_tables.items(source, 'bill')
        self.assertEqual(row, dict(line_id='private-id', amount='5'))
        self.assertEqual(positions['amount'], 'bill.entries, member 1[1]')
        self.assertNotIn('private-id', str((path, positions)))
        with self.assertRaises(tables.Invalid):
            record_tables.items(dict(source, entries={'other': ['private-id', '5']}), 'bill')
