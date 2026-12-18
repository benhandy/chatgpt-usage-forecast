"""Contextual item headings must still prove every extension and control."""
import unittest

from evidence.ordinary import review


def bill(head='Usage description,Usage quantity,Effective rate,Line total',
         row='Compute,3,4,12', extra=''):
    raw = ('Invoice number,X1\nCurrency,USD\n' + head + '\n' + row +
           '\nSubtotal,12\nAmount due,12\n' + extra)
    return review([raw.encode()])[0]


class ColumnTest(unittest.TestCase):
    def test_priced_items(self):
        for heading in ('Offering,Consumed,Unit cost,Total',
                        'Service name,Units consumed,Rate per unit,Extended amount',
                        'Charge description,Quantity used,Rate,Billed amount'):
            with self.subTest(heading=heading):
                self.assertEqual(bill(heading)['due'], '12')
                self.assertFalse(bill(heading, 'Compute,2,4,12')['ready'])

    def test_allocation_is_not_ownership(self):
        for label in ('Team', 'Department', 'Project', 'Cost center'):
            result = bill(f'{label},Service,Rate,Qty,Line amount',
                          'A,Compute,4,1,4\nB,Storage,4,2,8')
            self.assertEqual(result['due'], '12')
            self.assertNotIn('Account', str(result['items']))

    def test_no_guessing(self):
        for label in ('Extra fee','Unknown','Unit price','Total','Amount'):
            self.assertFalse(bill(f'Description,Qty,Rate,Amount,{label}', 'A,3,4,12,12')['ready'])
        self.assertFalse(bill('Offering,Consumed,Total','Compute,3,12')['ready'])

    def test_included_dispute(self):
        for key, prefix in (('', ''), ('Line ID,', 'L1,')):
            header = key + 'Category,Service,Units,Rate,Amount,Dispute status'
            row = prefix + 'Usage,Compute,3,4,12,'
            v = bill(header, row + 'Disputed in full (included in total)')
            self.assertTrue(v['contested'])
            self.assertEqual((v['due'], v['total']), ('12', '12'))
            self.assertFalse(bill(header, row + 'Not disputed')['contested'])
            for status in ('Disputed', 'Excluded', 'Pending', ''):
                self.assertFalse(bill(header, row + status)['ready'])
            self.assertFalse(bill(header, row + 'Undisputed',
                                  'Disputed item included,Compute,12\n')['ready'])
            self.assertFalse(bill(header, row.replace('Usage','Payment') + 'Undisputed')['ready'])
