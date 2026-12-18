"""Document structure never supplies invoice identity or financial authority."""
from unittest import TestCase

from benchmark.workbook import workbook
from evidence import charges, headings, ordinary


def preview(data):
    return ordinary.review([data.encode() if isinstance(data, str) else data])[0]


class ConnectedLayouts(TestCase):
    def test_tab_caption_is_neither_a_control_nor_a_link(self):
        def check(caption='Account balance 4', title='Account balance 4', extra=(), key='Invoice ID'):
            return preview(workbook({
                'Payment processing': [
                    ['Payment processing'],
                    ['Invoice ID', 'Line ID', 'Service month', 'Type', 'Amount', 'Currency'],
                    ['0004', '007', '2026-04', 'Service', 125, 'USD']],
                title: [[caption, *extra], [key, 'Type', 'Amount', 'Currency'],
                        ['0004', 'Total', 125, 'USD']],
            }))

        result = check()
        self.assertTrue(result['reconciled'])
        self.assertEqual(result['total'], '125')
        self.assertNotIn('0004', str(result))
        self.assertIn('repeats the worksheet title', str(result))
        for invalid in (check(title='Statement'), check(extra=(16,)), check(key='Invoice number'),
                        check('Account balance 4.50', 'Account balance 4.50'),
                        check('Account balance USD', 'Account balance USD')):
            self.assertFalse(invalid.get('reconciled'))
        raw = 'Account balance 4\nInvoice ID,Type,Amount,Currency\n001,Service,125,USD'
        self.assertFalse(preview(raw)['ready'])

    def test_three_level_pages_and_units_preserve_source_coordinates(self):
        tiers = ('Line,Service,Line,Line,Billing\nItem,Period,Item,Amount,\n'
                 'ID,Start,Type,Minor units,Currency\n')
        data = (tiers + 'a,2026-05-03,Service,135,USD\nPage 2 of 2\n' + tiers +
                'b,2026-05-04,Credit,-10,USD\n,,Total,125,USD')
        result = preview(data)
        self.assertTrue(result['reconciled'])
        self.assertEqual(result['total'], '1.25')
        self.assertIn('Row 9', str(result))
        self.assertIn('Amount D', str(result))
        self.assertFalse(preview(data.replace('Minor units', 'Major units', 1))['ready'])
        self.assertFalse(preview(data.replace('Item,Amount', 'Item,Price', 1))['ready'])

    def test_localized_scales_are_explicit_and_currency_checked(self):
        for data in (
            'Tipo di riga,Importo (centesimi),Valuta\nServizio,135,EUR\nTotale fattura,135,EUR',
            'Tipo de linha,Montante (centavos),Moeda\nServiço,135,BRL\nTotal da fatura,135,BRL',
            'Tipo de línea,Importe en céntimos,Moneda\nServicio,135,EUR\nTotal de la factura,135,EUR',
        ):
            result = preview(data)
            self.assertTrue(result['reconciled'])
            self.assertEqual(result['total'], '1.35')
            self.assertFalse(preview(data.replace(result['currency'], 'JPY'))['ready'])
        for qualifier in ('estimado', 'en miles', 'pendiente', '%'):
            self.assertFalse(preview(f'Tipo,Importe {qualifier},Moneda\nServicio,35,EUR')['ready'])
        self.assertFalse(preview('En centimes\nType,Montant,Devise\nService,135,EUR')['ready'])

    def test_distinct_keys_survive_aliases_and_tiers(self):
        sheet = [(1, ['Internal', 'Printed', 'Account', 'Account', 'Line', 'Cost', 'Billing']),
                 (2, ['Invoice ID', 'Invoice number', 'Name', 'ID', 'Type', 'USD', 'Currency']),
                 (3, ['009', '9', 'North', '0003', 'service', '15', 'USD'])]
        rows, _ = headings.prepare(sheet, multi=True)
        self.assertEqual([charges.key(h) for h in rows[0][1][:4]],
                         ['invoiceid', 'invoicenumber', 'accountname', 'accountid'])
        self.assertEqual(rows[-1], sheet[-1])
        for label in ('Facture', 'Factura', 'Statement ID', 'Billing document ID', 'Invoice #'):
            self.assertNotEqual(charges.key(headings.metadata_name(label)), 'invoiceid')
