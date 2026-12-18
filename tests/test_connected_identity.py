"""Public-path document twins. Authority follows document evidence only."""
from copy import deepcopy
from unittest import TestCase

from benchmark.workbook import workbook
from evidence.ordinary import review


CONTEXT = ['Issuer', 'Account', 'Revision', 'Billing month', 'Currency']
SCOPE = ['Private Issuer', 'A-01', '02', '2025-04', 'USD']
REFERENCE = dict(issuer='Private Issuer', account='A-01', revision='02', period='2025-04',
                 currency='USD', invoice_id='001-A', invoice_number='001-A', provenance='Private register')
DETAIL = [CONTEXT + ['Invoice ID', 'Line ID', 'Service date', 'Type', 'Amount'],
          SCOPE + ['001-A', '1', '2025-04-03', 'Service', '8.1249'],
          SCOPE + ['001-A', '2', '2025-04-09', 'Credit', '-0.1249']]
CHECK = [CONTEXT + ['Invoice number', 'Type', 'Amount'],
         SCOPE + ['001-A', 'Current charges', '8'],
         SCOPE + ['001-A', 'Opening balance', '7'],
         SCOPE + ['001-A', 'Payment on prior balance', '-3'],
         SCOPE + ['001-A', 'Amount due', '12']]
PAIR = [CONTEXT + ['Invoice ID', 'Invoice number'], SCOPE + ['001-A', '001-A']]


def read(*sheets, refs=None, **choices):
    raw = workbook({f'Page{i}':sheet for i,sheet in enumerate(sheets,1)})
    return review([raw], {'0':choices}, crosswalk=refs)[0]


def changed(table, index, value):
    result = deepcopy(table)
    for row in result[1:]:
        row[index] = value
    return result


class InvoiceIdentity(TestCase):
    def test_local_twins_and_external_reference(self):
        for permute in (False, True):
            d, s, p = DETAIL, CHECK, PAIR
            if permute:
                d, s, p = ([[*reversed(r)] for r in table] for table in [s,d,p])
            pending = read(d,s)
            self.assertFalse(pending['ready'])
            self.assertNotIn('total', pending)
            self.assertEqual(pending['partial']['total'], '8')
            self.assertEqual(pending['items'][0]['question']['key'], 'association')
            user = read(d,s,association='review')
            self.assertEqual(user['partial']['association'],'user')
            self.assertNotIn('due',user)
            self.assertFalse(user['ready'])
            self.assertEqual(read(d,s), pending)
            local = read(p,d,s)
            mapped = read(d,s,refs=[REFERENCE])
            self.assertIn('within the workbook', str(local))
            self.assertIn('Operator reference row 1', str(mapped))
            for result in (local,mapped):
                self.assertTrue(result['reconciled'])
                self.assertEqual((result['total'],result['due']),('8','12'))
                self.assertEqual((result['from_date'],result['to_date']),('2025-04-03','2025-04-09'))
                for secret in ('Private', '001-A', 'A-01'):
                    self.assertNotIn(secret,str(result))

    def test_distinct_reference_and_bounded_scope(self):
        different = changed(CHECK,5,'INV-7')
        approved = dict(REFERENCE,invoice_number='INV-7')
        self.assertEqual(read(DETAIL,different,refs=[approved])['due'],'12')
        conflict = read(DETAIL,different,refs=[REFERENCE])
        self.assertEqual(conflict['conflict'],'invoice_reference')
        self.assertNotIn('due',conflict)
        self.assertFalse(read(DETAIL,different,changed(PAIR,6,''))['ready'])
        scoped = [[[*r, 'Workspace' if not j else 'A'] for j,r in enumerate(table)]
                  for table in (DETAIL, different)]
        self.assertFalse(read(*scoped,refs=[approved])['ready'])
        result = read(*scoped,refs=[dict(approved,workspace='A')])
        self.assertTrue(result['reconciled'])

    def test_conflicts_are_never_repaired_by_assertions(self):
        for i,value in enumerate(('Other','A-02','03','2025-03','GBP','01-A')):
            for result in (read(DETAIL, changed(CHECK,i,value), refs=[REFERENCE], association='review'),
                           read(DETAIL, CHECK, changed(PAIR,i,value), refs=[REFERENCE])):
                self.assertFalse(result['ready'])
                self.assertNotIn('question',result['items'][0])
                self.assertNotIn('due',result)
        for extra in ('Workspace','Legal entity','Billed entity','Original invoice ID','Document type'):
            left, right = ([[r[0],extra if not j else value,*r[1:]] for j,r in enumerate(table)]
                           for table, value in ((DETAIL,'one'),(CHECK,'other')))
            self.assertFalse(read(left,right,refs=[REFERENCE])['ready'])

    def test_operator_record_validation_is_whole_table_and_exact(self):
        other = dict(REFERENCE,invoice_id='other',invoice_number='number')
        stale = dict(REFERENCE,period='2025-05')
        for references in ([], [REFERENCE]*65, [stale], [dict(REFERENCE,provenance='')],
                           [dict(REFERENCE,invoice_id='001A')], [dict(REFERENCE,revision='2')],
                           [dict(REFERENCE,verified=True)], [dict(REFERENCE,account='A-01 ')],
                           [REFERENCE,stale], [other,dict(other,invoice_number='third'),REFERENCE],
                           [other,dict(other,invoice_id='number',invoice_number='other'),REFERENCE],
                           [other,dict(other,invoice_id='number',invoice_number='third'),REFERENCE]):
            self.assertFalse(read(DETAIL,CHECK,refs=references)['ready'])
        self.assertTrue(read(DETAIL,CHECK,refs=[other,REFERENCE])['reconciled'])
        self.assertFalse(read(DETAIL,CHECK,PAIR,PAIR)['ready'])
        self.assertFalse(read(DETAIL,CHECK,[PAIR[0]+['Verified'], PAIR[1]+['yes']])['ready'])

    def test_two_identifiers_are_complementary_only_when_consistent(self):
        bound = [CHECK[0]+['Invoice ID']] + [r+['001-A'] for r in CHECK[1:]]
        result = read(DETAIL, bound)
        self.assertTrue(result['reconciled'])
        dual = [DETAIL[0]+['Invoice number']] + [r+['001-A'] for r in DETAIL[1:]]
        self.assertTrue(read(dual,CHECK)['reconciled'])
        for wrong in ('001-B',''):
            bad = deepcopy(dual)
            bad[1][-1] = wrong
            self.assertFalse(read(bad,bound)['ready'])
            self.assertFalse(read(bad)['ready'])
            self.assertFalse(read(dual,changed(bound,5,wrong))['ready'])

    def test_signed_gap_survives_binding_and_has_physical_coordinates(self):
        summary = deepcopy(CHECK)
        for amount, gap in [('8.01','-0.01'), ('7.99','0.01')]:
            summary[1][-1] = amount
            result = read(DETAIL,PAIR,summary)
            self.assertEqual(result['residual'],gap)
            self.assertIn('Sheet 3 · row 2',result['discrepancies'][0]['label'])
            self.assertNotIn('due',result)
            self.assertFalse(result['reconciled'])
        late = DETAIL + [SCOPE+['001-A','3','2025-04-30','Service','1']]
        self.assertEqual(read(late,CHECK,PAIR)['residual'],'1')
        self.assertFalse(read(DETAIL+[DETAIL[1]],CHECK,PAIR)['ready'])

    def test_date_bounds_do_not_manufacture_service_periods(self):
        for field in ('Posting date', 'Invoice date'):
            self.assertNotIn('from_date',review([f'{field},Amount,Currency\n2025-04-01,8,USD'.encode()])[0])
        dates = review([b'Billing month,Amount,Currency\n2024-02,8,USD'])[0]
        self.assertEqual((dates['from_date'], dates['to_date']),('2024-02-01','2024-02-29'))

    def test_unsupported_namespace_and_offsetting_subtotals(self):
        for name in ('Statement ID','Reference','Billing document ID','Original invoice ID','Line ID'):
            bad = deepcopy(CHECK)
            bad[0][5] = name
            self.assertFalse(read(DETAIL,bad,refs=[REFERENCE])['ready'])
        detail = [CONTEXT + ['Invoice ID','Line ID','Project','Type','Amount'],
                  SCOPE + ['001-A','1','East','Service','3'],
                  SCOPE + ['001-A','','East','Subtotal','3.01'],
                  SCOPE + ['001-A','2','West','Service','5'],
                  SCOPE + ['001-A','','West','Subtotal','4.99']]
        result = read(detail, CHECK, PAIR)
        self.assertFalse(result['reconciled'])
        self.assertNotIn('due',result)
        self.assertEqual({d['relation'] for d in result['discrepancies']},{'above','below'})
