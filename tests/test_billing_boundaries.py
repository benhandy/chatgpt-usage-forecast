"""Sums that agree numerically can still include unrelated money."""
from unittest import TestCase

from evidence.ordinary import review


class BillingBoundaries(TestCase):
    def test_provisional_or_conflicting_evidence(self):
        for text in (
            'Planned spend\nDescription,Amount,Currency\nService,20,USD\nTotal,20,USD',
            'Type,Description,Amount,Currency\nService,Credit memo,20,USD\nTotal,,20,USD',
            'Type,Status,Amount,Currency\nService,Draft,20,USD\nTotal,,20,USD',
            'Type,Tax,Amount,Currency\nService,3,20,USD\nTotal,3,20,USD',
            'Type,Scale,Amount,Currency\nService,cents,20,USD\nTotal,cents,20,USD',
            'Type,,Amount,Currency\nService,10,20,USD\nTotal,10,20,USD',
            'Service month,Type,Amount,Currency\n2026-03,Service,20,USD\n2026-04,Total,20,USD',
            'Service month,Service Date,Type,Amount,Currency\n2026-03,2026-04-02,Service,20,USD\n,,Total,20,USD',
        ):
            with self.subTest(text=text):
                self.assertFalse(review([text.encode()])[0]['ready'])

    def test_one_account_for_balance(self):
        for dimension in ['Provider','Entity','Account','Project']:
            rows = (dimension + ',Description,Amount,Currency\nX,Service,10,USD\nX,Previous balance,6,USD\n'
                    'Y,Payment on previous balance,-4,USD\nX,Amount due,12,USD')
            self.assertFalse(review([rows.encode()])[0]['ready'])
            self.assertEqual(review([rows.replace('Y,','X,').encode()])[0]['due'],'12')

    def test_no_cross_account_shortcut_or_sign_drift(self):
        data = b'Amount,Cost,Currency\n24,20,USD'
        layout = review([data],{'0':{'amount':'1'}})[0]['items'][0]['layout']
        self.assertFalse(review([data.replace(b'24,20',b'24-,20-')],memory={
            layout['key']:layout['value']})[0]['ready'])
        scoped = b'Account,Amount,Cost,Currency\nExample,24,20,USD'
        for key in [b'Account', b'Vendor', b'Billing account', b'Subscription', b'Company', b'Organization', b'Team']:
            r,_ = review([scoped.replace(b'Account',key)],{'0':{'amount':'2'}})
            self.assertEqual(r['total'],'20')
            self.assertNotIn('layout',r['items'][0])

    def test_unusable_charge_column_keeps_critical_alarm(self):
        q = b'Case ID,Critical,Baseline Pass,Candidate Pass\nZ,true,true,false'
        q_money = q.replace(b'Pass\n',b'Pass,Amount,Currency\n') + b',3,USD'
        for files in [[q_money],[q,b'Amount,Currency\n,USD'],[q,b'Cost,Amount,Currency\n8,7,USD']]:
            v,_ = review(files)
            self.assertFalse(v['ready'])
            self.assertTrue(v['operation']['critical'])
            self.assertNotIn('total',v)
        blank,_ = review([q.replace(b'Z,',b',')])
        self.assertIn('withheld',str(blank['operation']['facts']))

    def test_role_aliases_control_charges_even_with_usage(self):
        for role in ['Entry type','entryType','item_type','Typ']:
            text = f'Entry ID,{role},Amount,Currency,Input tokens\nA,Charge,20,USD,100\nB,Tax,2,USD,\n,Current charges total,22,USD,'
            r,_ = review([text.encode()])
            self.assertTrue(r['reconciled'])
            self.assertEqual(r['total'],'22')
            self.assertIn('tax', str(r['items']))
            self.assertFalse(review([text.replace(role,'Other').encode()])[0]['ready'])

    def test_order_from_header_and_repeated_control(self):
        data = ('Línea,Tipo,Fecha de servicio (DD/MM/YYYY),Importe,Moneda\n'
                ',Total,,20,USD\nA,Cargo,04/03/2026,20,USD\n,Total,,20,USD')
        r,_ = review([data.encode()])
        self.assertIn('Mar',r['caption'])
        self.assertEqual(r['total'],'20')
        self.assertTrue(r['reconciled'])
        self.assertFalse(review([data.replace('20','21',1).encode()])[0]['ready'])

    def test_metadata_can_override_apparent_arithmetic(self):
        for name, text in [('Price unit','USD_cents'), ('Billing basis','List price'),
                           ('Invoice status','Draft'), ('Status','Provisional'), ('Line status','Awaiting approval'),
                           ('Unit multiplier','0.01')]:
            data = f'Type,Amount,{name},Currency\nService,1200,{text},USD\nTotal,1200,{text},USD'
            self.assertFalse(review([data.encode()])[0]['ready'],name)
        for data in ['Entry,Amount,Currency\nService,10,USD\nNew charges,10,USD',
                     'Type,Amount USD cents,Currency\nService,$1100,USD\nTotal,$1100,USD',
                     'Month,Service date,Type,Amount,Currency\n,2026-04-15,Service,43,USD\n2026-02,,Total,43,USD',
                     'Service date,Type,Amount,Currency\n2026-04-15,Service,43,USD\n2026-02-01,Total,43,USD']:
            self.assertFalse(review([data.encode()])[0]['ready'])

    def test_reference_lines_cannot_be_made_billable_by_a_matching_footer(self):
        for heading in ('Type','Description'):
            for label in ('List price','Usage credits','Draft charge','Budget','Unit price',
                          'Prior charges','Rate','Already netted credit'):
                text = f'{heading},Amount,Currency\nService,30,USD\n{label},20,USD\nTotal,50,USD'
                self.assertFalse(review([text.encode()])[0]['ready'],label)
        self.assertFalse(review([b'Type,Label,Amount,Currency\nCharge,cents,4500,USD\nTotal,cents,4500,USD'])[0]['ready'])

class KeyedTables(TestCase):
    def test_one_document_scope_even_without_a_printed_control(self):
        for heading, left, right in [
            ('Provider', 'Issuer A', 'Issuer B'), ('Vendor', 'A', 'B'),
            ('Account ID', '002', '2'), ('Issue version', 'A', 'B'),
            ('Billing month', '2025-12', '2026-01'),
            ('Invoice month', '2025-12', '2026-01'),
        ]:
            for keys in ('Invoice ID', 'Invoice ID,Invoice number', 'Document UID'):
                with self.subTest(keys=keys, heading=heading):
                    ids = '090,010' if ',' in keys else '090'
                    def inspect(last):
                        return review([(f'{keys},{heading},Type,Amount,Currency\n'
                                       f'{ids},{left},Service,1,USD\n'
                                       f'{ids},{last},Service,2,USD').encode()])[0]
                    self.assertEqual(inspect(left).get('total'), '3')
                    bad = inspect(right)
                    self.assertFalse(bad['ready'])
                    self.assertNotIn('total', bad)

    def test_unkeyed_usage_can_span_providers(self):
        view = review([b'Provider,Type,Amount,Currency\nA,Service,1,USD\nB,Service,2,USD'])[0]
        self.assertEqual(view['total'], '3')

    def test_posting_classification_drives_the_contribution_trail(self):
        for field in ('Entry class','Posting type','Charge class','Txn type'):
            with self.subTest(field=field):
                view = review([(field+',Amount,Currency\nUsage,11,USD\nTax,1,USD\nCredit,-5,USD').encode()])[0]
                self.assertEqual(view['total'], '7')
                notes = view['items'][0]['notes']
                self.assertIn('Row 3 · tax $1', notes)
                self.assertIn('Row 4 · credit −$5', notes)

    def test_fee_is_a_posting_only_when_explicitly_typed(self):
        evidence = b'Type,Amount,Currency\nUsage,10,USD\nFee,1,USD'
        self.assertEqual(review([evidence])[0]['total'], '11')
        ambiguous = b'Type,Amount,Currency,Fee\nUsage,10,USD,1'
        self.assertFalse(review([ambiguous])[0]['ready'])

    def test_provider_allocation_requires_distinct_projects_and_one_issuer(self):
        rows = (b'Invoice ID,Line ID,Issuer,Project,Provider,Type,Amount,Currency\n'
                b'01,L1,Market,A,Cloud,Service,4,USD\n01,L2,Market,B,Storage,Service,2,USD')
        self.assertEqual(review([rows])[0]['total'], '6')
        for replacement in (b'Other,B', b'Market,A'):
            self.assertFalse(review([rows.replace(b'Market,B',replacement)])[0]['ready'])

    def test_punctuation_does_not_identify_two_distinct_bills(self):
        first = b'Invoice number,Type,Amount,Currency\nAB-001,Usage,1,USD'
        second = first.replace(b'AB-001', b'AB001')
        result = review([first, second])[0]
        self.assertEqual(result['title'], 'Files reviewed separately.')
        self.assertIn('may overlap', result['detail'])
        self.assertNotIn('total', result)
        self.assertEqual(len(result['facts']), 2)
