from unittest import TestCase

from benchmark.workbook import workbook
from evidence.ordinary import review


class Controls(TestCase):
    def test_no_implicit_fee_inclusion(self):
        raw = b'Invoice ID,Description,Amount,Currency,Fee (inclusion unknown)\nA,Service,10,USD,2'
        self.assertFalse(review([raw])[0]['ready'])
        result = review([raw.replace(b'Fee (inclusion unknown)',b'Fee included in amount')])[0]
        self.assertEqual(result['total'],'10')
        self.assertTrue(any('already included' in n for n in result['items'][0]['notes']))

    def test_repeated_printed_column(self):
        raw = (b'References,Entries,Amounts,Amounts,Invoice summary\n'
               b'Invoice No.,Details,Line amount,Currency,Invoice total\n'
               b'007,Service,4.44,EUR,5.55\n007,Setup,1.11,EUR,5.55')
        result = review([raw])[0]
        self.assertTrue(result['reconciled'],result)
        self.assertEqual(result['total'],'5.55')
        self.assertFalse(review([raw[:-1]+b'6'])[0]['ready'])
        self.assertEqual(review([raw.replace(b'5.55',b'5.58')])[0]['residual'],'-0.03')

    def test_horizontal_proof_has_actual_column(self):
        lines = [['Invoice ID','Description','Currency','Amount'],['001','Service','EUR','7.25']]
        checks = [['Invoice ID','Currency','Current charges','Amount due'],['001','EUR','7.25','7.26']]
        result = review([workbook({'Lines':lines, 'Summary':checks})])[0]
        self.assertEqual(result.get('balance_difference'),'-0.01',result)
        self.assertEqual(result['due_authority'],'printed only')
        self.assertIn('column D',result['facts'][-1])
        self.assertTrue(result['reconciled'])
        checks[1][-1]='7.25'
        result = review([workbook({'Summary':checks, 'Lines':lines})])[0]
        self.assertTrue(result['reconciled'])
        self.assertNotIn('from_date',result)
        checks[1][0]='1'
        self.assertFalse(review([workbook({'Summary':checks, 'Lines':lines})])[0]['ready'])

    def test_untyped_money_cannot_count_memo_as_a_charge(self):
        raw = b'Memo,Amount,Currency\nHosting,400,EUR\nCurrent charges,400,EUR\nAmount due,405,EUR'
        self.assertFalse(review([raw])[0]['ready'])

    def test_sparse_ledger_needs_direct_binding(self):
        header = b'Issuer,Account,Revision,Billing month,Invoice ID,Invoice number,Type,Amount,Currency\n'
        a = b'North,ABC,1,2025-02,01,,Service,14,USD\n'
        b = b'North,ABC,1,2025-02,,A,Credit,-2,USD\n'
        control = b'North,ABC,1,2025-02,01,A,Current charges,12,USD'
        self.assertEqual(review([header+a])[0]['total'],'14')
        self.assertTrue(review([header+a+b+control])[0]['reconciled'])
        for invalid in (control.replace(b'01,A', b',A'),control.replace(b'ABC',b'DEF'),
                        control.replace(b'01,A',b'1,A'),control.replace(b'Current charges',b'Amount due')):
            self.assertFalse(review([header+a+b+invalid])[0]['ready'])

    def test_localized_identity_and_period(self):
        for ref in ('Line ref','ID de ligne','ID riga','Positions-ID'):
            raw = (ref+',Currency,Type,Amount\n1,USD,Service,50\n1,USD,Service,20').encode()
            self.assertFalse(review([raw])[0]['ready'])
        for month in ('Bill month','Mese di fatturazione','Mês de faturação'):
            raw = (month+',Invoice ID,Type,Currency,Amount\n2025-06,A,Service,USD,20\n'
                   '2025-05,A,Service,USD,30\n2025-06,A,Total,USD,50').encode()
            self.assertFalse(review([raw])[0]['ready'])

    def test_row_identity_and_unassigned_costs(self):
        raw = (b'Invoice identifier,Row ID,Charge type,Value,Currency\n'
               b'01,A,Service,4,USD\n01,A,Service,5,USD\n01,,Current charges,9,USD')
        self.assertFalse(review([raw])[0]['ready'])
        self.assertFalse(review([raw.replace(b'01,A,Service,5',b',B,Service,5')])[0]['ready'])
        self.assertTrue(review([raw.replace(b'01,A,Service,5',b'01,B,Service,5')])[0]['reconciled'])

    def test_explicit_description_cannot_override_summary(self):
        raw = (b'Type,Description,Amount,Currency\nCharge,Compute,3,USD\n'
               b'Current charges,Total for this period,3,USD')
        self.assertTrue(review([raw])[0]['reconciled'])
        self.assertFalse(review([raw.replace(b'Current charges',b'Charge')])[0]['ready'])

    def test_invoice_facts_apply_to_one_table_only(self):
        raw = (b'Issuer,Sample\nInvoice number,ABC\nCurrency,GBP\n'
               b'Service period,2025-01-01 to 2025-01-31\n'
               b'Line ID,Service date,Description,Amount\n'
               b'01,2025-01-11,Service,21\n02,2025-01-12,Service credit,-2\n'
               b',,Current charges,19')
        result = review([raw])[0]
        self.assertTrue(result['reconciled'],result)
        self.assertEqual(result['currency'],'GBP')
        self.assertIn('Row 7 · credit',str(result))
        for other in (raw.replace(b'2025-01-12',b'2025-02-12'),raw.replace(b'Currency,GBP',b'Currency,GBP\nCurrency,CAD')):
            self.assertFalse(review([other])[0]['ready'])

    def test_competing_current_charge_controls(self):
        lines = [['Invoice ID','Service date','Type','Amount','Currency'],
                 ['001','2025-04-03','Service','2.40','USD'],
                 ['001','','Current charges','2.40','USD']]
        summary = [['Invoice ID','Type','Currency','Amount'],['001','Current charges','USD','2.41']]
        for bundle in ({'A':lines,'B':summary},{'B':summary,'A':lines}):
            result = review([workbook(bundle)])[0]
            self.assertFalse(result['ready'])
            self.assertNotIn('total',result)
            self.assertEqual(result.get('conflict'),'printed_totals',result)


class PrintedDueTest(unittest.TestCase):
    def test_printed_balance_is_not_checked_payable(self):
        lines = [['Invoice ID','Description','Currency','Amount'],['001','Service','EUR','7.25']]
        checks = [['Invoice ID','Currency','Current charges','Amount due'],['001','EUR','7.25','7.26']]
        result = review([workbook({'Lines': lines,'Summary': checks})])[0]
        self.assertNotIn('due',result)
        self.assertEqual(result['printedDue'],'7.26')
        self.assertEqual(result['due_authority'],'printed only')
