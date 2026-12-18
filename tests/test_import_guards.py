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
        for field in ('Billing entity','Revision number','Tenant','Payer Account ID','Company name','Customer name'):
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

    def test_explicit_invoice_context_does_not_scope_a_running_check(self):
        base = (b'Invoice ID,Account ID,Type,Project,Amount,Currency\n'
                b'01,A,Service,X,10,USD\n01,A,Subtotal,,10,USD\n'
                b'01,A,Tax,,1,USD\n01,A,Total,,11,USD')
        self.assertTrue(review([base])[0]['reconciled'])
        self.assertEqual(review([base.replace(b',,10,',b',,12,')])[0]['residual'],'-2')
        self.assertFalse(review([base.replace(b'A,Total',b'B,Total')])[0].get('reconciled'))

    def test_summary_annotations_do_not_establish_identity_or_units(self):
        detail = [['Invoice ID','Team','Service date','Amount','Currency'],['01','X','2026-03-01','3','USD']]
        control = [['Invoice ID','Type','Amount cents','Currency','Memo','Team'],
                   ['01','Total','300','USD','not for display','X']]
        def check():
            tabs = [(i,list(enumerate(rows,1))) for i,rows in enumerate([detail, control],1)]
            with patch('evidence.tables.read',return_value=tabs):
                return review([b'book'])[0]
        result = check()
        self.assertTrue(result['reconciled'])
        self.assertNotIn('not for display',str(result))
        control[1][-1] = 'Y'
        self.assertFalse(check()['ready'])
        control[1][-1] = 'X'
        control[0][2] = 'Amount micros'
        self.assertFalse(check().get('reconciled'))

    def test_period_must_agree_even_when_control_precedes_lines(self):
        for name in ('Billing month','Billing period','Service period'):
            for tag in ('Invoice','Invoice number','Invoice ID'):
                data = (f'{tag},{name},Line number,Type,Amount,Currency\n'
                        'A,2026-03,3,Total,10,USD\nA,2026-03,1,Service,3,USD\n'
                        'A,2026-03,2,Service,7,USD').encode()
                self.assertTrue(review([data])[0]['reconciled'])
                self.assertFalse(review([data.replace(b'03,3,Total', b'04,3,Total')])[0]['ready'])
                self.assertFalse(review([data.replace(b'03,2,Service', b'03,1,Service')])[0]['ready'])
        overlap = data.replace(b'Line number',b'Line ID').replace(b'03,2,Service,7',b'03,1,Service,3')
        self.assertFalse(review([overlap])[0]['ready'])

    def test_public_example_rebuilds_and_reconciles(self):
        from benchmark.reconciliation.example import example
        from pathlib import Path
        copy = Path(__file__).resolve().parents[1]/'examples/imports/departments.xlsx'
        self.assertEqual(copy.read_bytes(), example())
        result = review([example()])[0]
        self.assertTrue(result['reconciled'])
        self.assertEqual((result['total'],result['due']), ('200','215'))

    def test_preamble_conflicts_and_unassigned_amounts(self):
        from benchmark.workbook import workbook
        lines = [['Invoice ID','Service date','Line ID','Project','Type','Currency','Amount'],
                 ['01','2025-01-01','1','A','Service','USD',10],
                 ['01','2025-01-02','2','B','Service','USD',20]]
        summary = [['Invoice ID','Type','Amount','Currency'],['01','Total',30,'USD'],
                   ['01','Previous balance',2,'USD'],['01','Amount due',32,'USD']]

        def check(*prefix, **extra):
            return review([workbook({'Lines':lines,'Summary':[*prefix,*summary],**extra})])[0]

        self.assertEqual(check()['due'],'32')
        for field,value in [('Project','A'),('Department','Other'),('Invoice identifier','02'),
                            ('Invoice No','01'),('Service month','2025-03')]:
            self.assertFalse(check([field,value])['ready'])
        for role in ['Surcharge','Fee','Unfamiliar','Chargeback']:
            self.assertFalse(check(unknown=[[role,99]])['ready'])
        lines[0][1] = 'Billing period start'
        self.assertFalse(check()['ready'])

    def test_single_sheet_statement_scope(self):
        for name in ('Company ID','Organization ID','Account name','Charge period','Customer ID'):
            raw = (f'Invoice ID,{name},Type,Currency,Amount\n'
                   'A,2026-03,Service,USD,30\nA,2026-04,Total,USD,30').encode()
            self.assertFalse(review([raw])[0]['ready'])

    def test_missing_scope_is_not_described_as_a_conflict(self):
        from benchmark.workbook import workbook
        detail = [['Invoice ID','Service month','Amount','Currency'],['01','2026-03',12,'USD']]
        check = [['Invoice ID','Type','Amount','Currency','Account ID'],['01','Total',12,'USD','02']]
        data = workbook({'Charges':detail,'Summary':check})
        preview = review([data])[0]
        self.assertFalse(preview['ready'])
        self.assertIn('lacks a matching account', preview['items'][0]['error'])

    def test_monthly_cover_can_veto_but_never_establish_a_match(self):
        from pathlib import Path
        from benchmark.workbook import workbook
        folder = Path(__file__).resolve().parents[1]/'examples/imports'
        self.assertEqual(review([(folder/'carryover.xlsx').read_bytes()])[0]['due'],'7450')
        self.assertEqual(review([(folder/'penny.xlsx').read_bytes()])[0]['residual'],'-0.01')
        data = [['Invoice ID','Service date','Amount','Currency'],['01','2026-05-02','30','USD']]
        for month, ref in [('2026-05','01'),('2026-04','01'),('2026-05','1')]:
            cover = [['Team · Monthly statement',month],['Statement ID',ref]]
            preview = review([workbook({'Cover':cover,'Detail':data})])[0]
            self.assertEqual(preview['ready'], (month,ref)==('2026-05','01'))
            self.assertFalse(preview.get('reconciled'))
