"""Fictional controls, notation, and customer-visible consequences."""
from decimal import Decimal
from unittest import TestCase

from benchmark.workbook import workbook
from evidence import charges as c
from evidence.ordinary import review


def read(raw, **choices):
    data = raw.encode() if isinstance(raw,str) else raw
    return review([data], {'0':choices})[0]


def ask(raw, **choices):
    return read(raw,**choices)['items'][0]['question']


ORDERS = """Line ID,Currency,Amount A,Amount B,Private
a,KWD,38.266,38.466,contact-only
b,KWD,168.232,168.524,contact-only
c,KWD,208.720,209.006,contact-only"""


class DecimalChoices(TestCase):
    def test_consequences_and_replay(self):
        q = ask(ORDERS)
        self.assertEqual(q['key'], 'amount')
        self.assertNotIn('contact-only', str(q))
        for option, example, small, large in zip(q['options'], ['38.266','38.466'],
                                                ['415.218','415.996'], ['415,218','415,996']):
            self.assertIn('Row 2', option['detail'])
            for value in (example,small,large):
                self.assertIn(value, option['detail'])
            column = option['value']
            question = ask(ORDERS,amount=column)
            self.assertIn(example, question['text'])
            self.assertEqual(question['key'], 'numbers')
            for selection, total in zip(question['options'],[small,large]):
                self.assertIn('dinars', selection['label'])
                self.assertIn(total, selection['detail'])
                result = read(ORDERS,amount=column,numbers=selection['value'])
                self.assertFalse(result['reconciled'])
                self.assertEqual(result['total'], total.replace(',',''))
            self.assertEqual(ask(ORDERS,amount=column),question)
        self.assertEqual(ask(ORDERS),q)
        self.assertEqual([o['label'] for o in ask(ORDERS,amount='2')['options']],
                         ['38 dinars and 266 fils','38,266 dinars'])

    def test_same_first_row_and_total_different_attribution(self):
        data = 'Type,Currency,Amount\nService,USD,10\nService,USD,1.234\nCredit,USD,(1.234)\nTotal,USD,10'
        q = ask(data)
        self.assertIn('Row 3', q['why'])
        self.assertEqual(q['key'], 'numbers')
        self.assertTrue(all('$10 in charge lines' in o['detail'] for o in q['options']))
        for style, credit in [('dot','$1.234'),('comma','$1,234')]:
            result = read(data,numbers=style)
            self.assertIn(credit, result['detail'])
            self.assertEqual(result['total'],'10')

    def test_typed_control_in_both_directions(self):
        for token in ('1.234','1,234'):
            for amount in ('1.234','1234'):
                for first,last in ((f'"{token}"',amount),(amount,f'"{token}"')):
                    raw = ('[{"Type":"charge","Currency":"USD","Amount":'+first+'},'
                           '{"Type":"total","Currency":"USD","Amount":'+last+'}]')
                    result = read(raw)
                    self.assertEqual(result['total'],amount)
                    self.assertTrue(result['reconciled'])
                    self.assertIn('total on row 3',str(result['items']))
                data = workbook({'Ledger':[['Type','Currency','Cost'],['Service','KWD',token],
                                            ['Total','KWD',Decimal(amount)]]})
                self.assertEqual(read(data)['total'],amount)

    def test_no_circular_control_or_payable_shortcut(self):
        for control in ('total,USD,1.234','total,USD,99','amount due,USD,1234'):
            data = 'Type,Currency,Amount\ncharge,USD,1.234\n' + control
            self.assertEqual(ask(data)['key'],'numbers')
        data = 'Type,Currency,Amount\nservice,USD,1.234\ntotal,USD,1.234'
        for style in ('dot','comma'):
            self.assertTrue(read(data,numbers=style)['reconciled'])

    def test_same_scope_checks_and_disagreement(self):
        header = 'Type,Currency,Project,Amount\n'
        scoped = header + 'service,USD,A,1.234\nservice,USD,B,2\nsubtotal,USD,A,1234'
        result = read(scoped)
        self.assertEqual(result['total'],'1236')
        self.assertFalse(result['reconciled'])
        self.assertEqual(ask(scoped.replace(',A,1234',',A,1236'))['key'],'numbers')
        conflicting = (header + 'service,USD,A,1.234\nsubtotal,USD,A,1234\n'
                       'service,USD,B,"1,234"\nsubtotal,USD,B,1234')
        self.assertIn('conflicting number formats',read(conflicting)['items'][0]['error'])

    def test_only_an_independent_total_can_constrain_another_sheet(self):
        fields = ['currency','amount','type']
        cols = c.amounts(fields)
        for kind in ('total','service'):
            rows = [(2,dict(currency='USD',type=kind,amount='1.234'))]
            def parse(control):
                return c.candidates(rows, fields, cols, 'currency', {}, independent_total=control)
            for n in (None, ('USD',1234*c.SCALE+1)):
                with self.assertRaises(c.Question):
                    parse(n)
            self.assertEqual(parse(('USD',1234*c.SCALE))[1],'comma')
            self.assertEqual(parse(('USD',1234*c.SCALE//1000))[1],'dot')
            with self.assertRaises(c.Invalid):
                parse(('EUR',1234*c.SCALE))

    def test_no_cross_column_or_typed_cell_inference(self):
        data = ('[{"Type":"charge","Currency":"USD","Amount":1.234},'
                '{"Type":"tax","Currency":"USD","Amount":"1.234"}]')
        self.assertEqual(ask(data)['key'],'numbers')
        self.assertEqual(read(data,numbers='comma')['total'],'1235.234')
        replay = data.replace('"Type":','"Line ID":"a","Type":').replace('tax','charge')
        self.assertIn('Conflicting line ID',read(replay)['items'][0]['error'])
        other = 'Type,Currency,Amount A,Amount B\nService,USD,1.23,1.234'
        self.assertEqual(ask(other,amount='3')['key'],'numbers')
        self.assertEqual(read(other,amount='2')['total'],'1.23')

    def test_structured_decimal_notation(self):
        raw = 'Type,Currency,Amount,Decimal separator\nService,USD,1.234,dot\nTax,USD,2,dot'
        self.assertEqual(read(raw)['total'],'3.234')
        self.assertEqual(read(raw.replace('dot','comma'))['total'],'1236')
        self.assertFalse(read(raw,numbers='comma')['ready'])
        for suffix in ('','comma','private-token'):
            result = read(raw[:-3]+suffix)
            self.assertFalse(result['ready'])
            self.assertNotIn('private-token',str(result))
        self.assertEqual(ask(raw.replace('Decimal separator','Notes'))['key'],'numbers')

    def test_unit_and_notation_are_distinct_questions(self):
        data = 'Line ID,Amount (USD or USD cents)\na,1.234'
        q = ask(data)
        self.assertEqual(q['key'],'scale')
        self.assertIn('$1.234 or $1,234',q['options'][0]['detail'])
        self.assertIn('$12.34',q['options'][1]['detail'])
        self.assertEqual(ask(data,scale='major')['key'],'numbers')
        self.assertEqual(read(data,scale='major',numbers='comma')['total'],'1234')
        self.assertEqual(read(data,scale='cents')['total'],'12.34')

    def test_grouping_negative_precision_and_units(self):
        for separator in ('\u00a0','\u2009','\u202f',' '):
            for token in ('(1+234,56)','1+234,56-'):
                raw = 'Type;Currency;Amount\ncredit;EUR;' + token.replace('+',separator)
                self.assertEqual(read(raw)['total'],'-1234.56')
        for unit,ccy,total in [('minor','KWD','1.234'),('cents','USD','12.34'),('minor','JPY','1234')]:
            raw = f'Type,Currency,Amount {unit}\nservice,{ccy},1234'
            self.assertEqual(read(raw)['total'],total)
        for bad in ('Amount micros','Amount thousands','Amount cents'):
            self.assertFalse(read(f'Type,Currency,{bad}\nservice,KWD,1000000')['ready'])
        raw = 'Line ID;Currency;Amount\na;EUR;1.234\nb;EUR;0.000000000001'
        self.assertEqual(read(raw)['total'],'1.234000000001')
        for tail in ('','0.1234567890123','2,34','private-token'):
            invalid = read(raw+'\nc;EUR;'+tail)
            self.assertFalse(invalid['ready'])
            self.assertNotIn('private-token',str(invalid))
