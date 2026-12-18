"""Physical billing coordinates and narrow header composition."""
from copy import deepcopy
from unittest import TestCase

from evidence import headings, ordinary, tables


def read(text):
    return ordinary.review([text.encode()])[0]


class Headings(TestCase):
    def test_flat_tables_and_operational_roles_unchanged(self):
        for text in ('Type,Amount,Currency\nService,12,USD',
                     'Project,Requests,Account name\nOne,11,Example',
                     'Case ID,Baseline Pass,Candidate Pass,Critical,Montant,Devise\nA,true,false,true,9,EUR',
                     'Date,Requests,Service cost,Currency\n2026-01-01,2,3,USD'):
            sheet = tables.read(text.encode())[0][1]
            data, notes = headings.prepare(sheet)
            self.assertIs(data, sheet)
            self.assertFalse(notes)
        self.assertTrue(read('Baseline Pass,Candidate Pass,Critical,Amount,Currency\n'
                             'true,false,true,7,USD')['operation']['critical'])

    def test_two_level_pages_keep_coordinates_and_values(self):
        title = 'Invoice for March\nPage 1 of 2\n'
        heading = 'Line,Line,Service,Amount,Billing\nID,Type,Date,USD cents,Currency\n'
        text = (title + heading + 'a,Service,2026-03-01,1245,USD\nPage 2 of 2\n'
                + heading + 'b,Credit,2026-03-02,15-,USD\n,Total,,1230,USD')
        source = tables.read(text.encode())[0][1]
        before = deepcopy(source)
        data, notes = headings.prepare(source)
        self.assertEqual(source, before)
        self.assertEqual([i for i, _ in data], [1, 2, 4, 5, 9, 10])
        self.assertIn('6, 7, 8', str(notes))
        self.assertEqual(data[-2][1][3], '15-')
        result = read(text)
        self.assertEqual(result['total'], '12.3')
        self.assertTrue(result['reconciled'])
        for changed in (text.replace('2 of 2', '3 of 3'), text.replace('of 2', 'of 3'),
                        text.replace('USD cents', 'USD', 1), text.replace('Type,Date', 'Date,Type', 1)):
            self.assertFalse(read(changed)['ready'])

    def test_group_headings_and_section_cross_check(self):
        ledger = ('Reference,,,Values,\nLine ID,Project,Type,Currency,Amount\n'
                  'Project: North\na,North,Service,USD,30\nProject South\n'
                  'b,South,Service,USD,20\n,,Statement total,USD,50')
        result = read(ledger)
        self.assertEqual(result['total'], '50')
        self.assertTrue(result['reconciled'])
        self.assertIn('3, 5', str(result['items']))
        for variant in (ledger.replace('b,South', 'b,North'), ledger.replace('b,South', 'b,'),
                        ledger + '\nProject Missing', ledger.replace('Project South', 'Project South,,,USD,50')):
            self.assertFalse(read(variant)['ready'])

    def test_localized_headings_retain_signed_detail_and_ignore_notes(self):
        data = ('Fecha de servicio;Tipo de línea;Importe;Moneda;Nota\n'
                '2026-04-01;Servicio;100,20;EUR;private\n'
                '2026-04-02;Crédito;2,30-;EUR;Total\n;Total de factura;97,90;EUR;')
        result = read(data)
        self.assertTrue(result['reconciled'])
        self.assertEqual(result['total'], '97.9')
        self.assertIn('Apr', result['caption'])
        self.assertNotIn('private', str(result))
        self.assertFalse(read(data.replace('Servicio', 'Anulado'))['ready'])
        self.assertFalse(read(data.replace('Importe', 'Importe (%)'))['ready'])
        self.assertFalse(read(data.replace('Importe', 'Importe pagado'))['ready'])

    def test_ambiguous_costs_and_altered_page_keep_both_candidates(self):
        text = ('Line,Line,Cost,Cost,Billing\nID,Type,A,B,Currency\n'
                '1,service,10,15,USD\n2,service,3,4,USD')
        result = read(text)
        self.assertFalse(result['ready'])
        options = result['items'][0]['question']['options']
        self.assertEqual([x['value'] for x in options], ['2', '3'])
        self.assertNotIn('total', result)
        self.assertFalse(read(text + '\nLine ID,Line type,Cost B,Cost A,Currency\n3,service,7,3,USD')['ready'])

    def test_hidden_overrides_and_controls_do_not_disappear(self):
        text = 'Type,Amount,Currency\nService,1245,USD\nTotal,1245,USD'
        for line in ('Amounts in USD cents', 'USDcents', 'FY27 Budget projection', 'All figures in EUR',
                     'Estimate', ',Missing basis,', 'Other,9000', 'Balance,private,123', 'Page 2 of 2'):
            outcome = read(line + '\n' + text)
            self.assertFalse(outcome['ready'], line)
            self.assertNotIn('private', str(outcome))
        self.assertFalse(read(text + '\nType,Amount,Currency')['ready'])

    def test_unresolved_competing_amounts_and_categories(self):
        for heading in ('Amount in thousands', 'Estimated cost', '', 'Montant TTC'):
            self.assertFalse(read(f'Type,Amount,Currency,{heading}\nService,12,USD,600')['ready'])
        data = 'Tipo,Descripción,Importe,Moneda\nServicio,Gesamtsumme,9,EUR'
        self.assertFalse(read(data)['ready'])

    def test_exact_cloud_signatures_are_not_rewritten(self):
        text = ('date,chargeType,billingCurrency,costInBillingCurrency,costInPricingCurrency,'
                'pricingCurrency,Legal entity\n2026-04-02,Usage,EUR,12,15,USD,Test')
        sheet = tables.read(text.encode())[0][1]
        data, notes = headings.prepare(sheet)
        self.assertIs(data, sheet)
        self.assertFalse(notes)
        self.assertFalse(read(text.replace('costInBillingCurrency', 'costInBillingCurrencyEstimate'))['ready'])

    def test_deadline_is_respected(self):
        sheet = [(1, ['Type', 'Amount', 'Currency']), (2, ['Service', '100', 'USD'])]
        with self.assertRaises(TimeoutError), tables.limited(-1):
            headings.prepare(sheet)
