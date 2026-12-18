"""Boundary cases from the independent import challenge."""
import json
import unittest
from unittest.mock import patch

from evidence import tables
from evidence.ordinary import review


class ImportGuards(unittest.TestCase):
    def test_padding_counted_across_files(self):
        sparse = json.dumps([{'a':1}]*7 + [{'a':1,'b':2,'c':3}]).encode()
        with patch.object(tables, 'MAX_CELLS', 40), tables.limited():
            tables.read(sparse)
            with self.assertRaises(tables.Invalid):
                tables.read(sparse)

    def test_controls_keep_value_types(self):
        records = b'[{"Type":"Total","Currency":"USD","Amount":1.234},{"Type":"Service","Currency":"USD","Amount":"1234"},{"Type":"Total","Currency":"USD","Amount":"1.234"}]'
        self.assertFalse(review([records])[0]['ready'])

    def test_extra_sections_and_scope(self):
        detail = [['Invoice ID','Service date','Amount','Currency'],['01','2026-03-01','3','USD']]
        total = [['Invoice ID','Type','Amount','Currency'],['01','Total','3','USD']]

        def checked(*sheets):
            tabs = [(i,list(enumerate(rows,1))) for i,rows in enumerate(sheets,1)]
            with patch('evidence.tables.read', return_value=tabs):
                return review([b'book'])[0].get('reconciled')

        self.assertTrue(checked(detail, total))
        for label in ('Credit memo','Tax','Prepaid draw','Payment'):
            self.assertFalse(checked(detail, total, [[label,'89']]))
        for field in ('Billing entity','Revision number','Tenant','Payer Account ID'):
            self.assertFalse(checked([detail[0]+[field], detail[1]+['A']],
                                     [total[0]+[field], total[1]+['B']]))
        self.assertFalse(checked(detail, [['Metric','Currency','Amount'],['Total','USD','3']]))

    def test_layout_depends_on_joint_signs_and_valid_alternatives(self):
        data = b'Line ID,Type,Amount,Cost,Currency\n1,Service,90,100,USD\n2,Service,-10,-20,USD'
        layout = review([data], {'0':{'amount':'2'}})[0]['items'][0]['layout']
        memory = {layout['key']:layout['value']}
        for other in (data.replace(b'90,100',b'90,-100').replace(b'-10,-20',b'-10,20'),
                      data.replace(b',100,',b',,'),data.replace(b',100,',b',bad,')):
            self.assertFalse(review([other],memory=memory)[0]['ready'])
        self.assertEqual(review([data],memory=memory)[0]['total'],'80')
