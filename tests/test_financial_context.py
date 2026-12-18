"""Counterfactuals use independent decimal arithmetic and real import bytes."""
import unittest
from decimal import Decimal

from benchmark.workbook import workbook
from evidence.ordinary import review

BASE = """Invoice number,A7
Currency,USD
Description,Quantity,Rate,Amount
Compute,4,25,100
Subtotal,100
"""
PAY = 'Payment applied to this invoice,30'
CREDIT = 'Credit applied to this invoice,10'


def bill(*controls, due='70', body=BASE):
    end = [] if due is None else ['Amount due,' + due]
    return (body + '\n'.join([*controls, *end]) + '\n').encode()


def read(raw):
    return review([raw])[0]


class ContextTest(unittest.TestCase):
    def held(self, raw):
        v = read(raw)
        self.assertFalse(v['ready'], v)
        self.assertFalse({'total', 'due', 'reconciled'} & v.keys(), v)

    def test_unallocated_payments(self):
        for label in ('Paid', 'Payment received', 'Payments applied', 'Account payment'):
            self.held(bill(label+',30'))
        self.assertEqual(read(bill('Opening balance,0','Payments,30'))['due'], '70')
        self.held(bill('Opening balance,0'))

    def test_scoped_movements(self):
        for payment, credit in [('30',None),('100',None),('0',None),('29.99','10'),(None,'10')]:
            controls = []
            expected = Decimal('25') * 4
            if payment is not None:
                controls.append('Payment applied to this invoice,' + payment)
                expected -= Decimal(payment)
            if credit is not None:
                controls.append(CREDIT)
                expected -= Decimal(credit)
            v = read(bill(*controls, due=str(expected)))
            self.assertTrue(v['ready'], v)
            self.assertTrue(v['invoice_only'])
            self.assertEqual(Decimal(v['due']), expected)
            self.assertEqual(v['total'], '100')
            self.assertNotIn('Opening balance', str(v['bridge']))
            self.held(bill(*controls, due=str(expected + Decimal('0.01'))))

    def test_signed_credit_included_once(self):
        body = BASE.replace('Subtotal,100', 'Service credit,1,-10,-10\nSubtotal,90')
        self.assertEqual(read(bill(PAY, due='60', body=body))['due'], '60')
        self.held(bill(PAY, CREDIT, due='50', body=body))
        v = read(bill('Opening balance,5','Payments,30','Credit applied to account,10', due='65'))
        self.assertEqual((v['total'],v['due']), ('100','65'))
        self.held(bill('Payments,30','Credit applied to account,10', due='60'))

    def test_conflicts(self):
        for raw in (bill(PAY, PAY, due='40'), bill(PAY,'Payments,30',due='40'),
                    bill(PAY,'Opening balance,0'), bill(PAY, due=None),
                    bill(PAY,'Invoice number,A8'), bill(PAY.replace('30','GBP 30')),
                    bill(PAY.replace('30','-30'),due='130'), bill(CREDIT,CREDIT,due='80'),
                    bill(CREDIT.replace('10','-10'),due='110'),
                    bill(PAY).replace(b'Amount due', b'Closing balance'),
                    bill('Payment applied to invoice B,30')):
            self.held(raw)

    def test_dispute_and_adjustments(self):
        v = read(bill(PAY, 'Disputed item included,Compute,100'))
        self.assertTrue(v['contested'])
        self.held(bill(PAY, 'Disputed item included,Compute,99'))
        self.assertEqual(read(bill('Tax,5','Invoice total,105',PAY,due='75'))['due'],'75')
        self.held(bill('Tax,5','Tax,5','Invoice total,110',PAY,due='80'))

    def test_identical_receipts_need_distinct_ids(self):
        identity = ['Invoice number','A7']
        def packet(second, owner=identity):
            return workbook({'Invoice':[line.split(',') for line in bill(PAY).decode().splitlines()],
                'Receipts':[owner,['Receipt ID','Posted','Payment amount'],
                            ['R1','2026-04-02','15'],[second,'2026-04-02','15']]})
        self.assertEqual(read(packet('R2'))['due'],'70')
        self.held(packet('R1'))
        self.held(packet('R2',['Invoice number','A8']))

    def test_tax_basis_and_duplicate_tax(self):
        body = BASE.replace('Subtotal', 'Subtotal before tax')
        raw = bill('Tax,5','Total including tax,105', PAY, due='75', body=body)
        self.assertEqual(read(raw)['due'], '75')
        self.held(raw.replace(b'Tax,5\n', b''))
        self.held(raw.replace(b'tax,105', b'tax,106').replace(b'due,75', b'due,76'))
        self.held(raw.replace(b'Compute', b'Compute including tax'))
        lines = BASE.replace('Subtotal,100', 'Tax,1,5,5\nSubtotal,105')
        self.assertEqual(read(bill(PAY, due='75', body=lines))['due'], '75')
        self.held(bill('Tax,5', 'Invoice total,110', PAY, due='80', body=lines))
