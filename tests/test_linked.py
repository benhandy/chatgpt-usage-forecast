"""Linked payment schedules corroborate the statement once."""
import unittest
from benchmark.workbook import workbook
from evidence.ordinary import review


class LinkedTest(unittest.TestCase):
    def test_linked_tabs(self):
        identity = ['Invoice number','B20']
        heading = ['Description','Quantity','Rate','Amount']
        tabs = {'Summary':[identity,['Currency','USD'],['Subtotal','8'],['Payments','5'],
                           ['Opening balance','10'],['Amount due','13']],
                'Seats':[identity,heading,['Seat','1','2','2']],
                'Usage':[identity,heading,['Usage','3','2','6']],
                'Payments':[identity,['Receipt ID','Posted','Payment amount'],
                            ['R1','2026-03-01','2'],['R2','2026-03-02','3']]}
        def read(**changes):
            return review([workbook(tabs | changes)])[0]
        self.assertEqual(read()['due'], '13')
        self.assertIn('2 receipts match',str(read()['items']))
        for bad in (dict(Usage=tabs['Usage'][1:]),dict(Seats=[['Invoice number','B21']]+tabs['Seats'][1:]),
                    dict(Other=tabs['Payments']),dict(Other=tabs['Summary']),
                    dict(Usage=tabs['Seats'])):
            self.assertFalse(read(**bad)['ready'])
        for end in (['R1','2026-03-02','3'],['R2','2026-03-02','4'],['R2','invalid','3']):
            self.assertFalse(read(Payments=tabs['Payments'][:-1]+[end])['ready'])
