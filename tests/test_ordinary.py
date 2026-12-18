import json
from pathlib import Path
from unittest import TestCase
from evidence.ordinary import review

BILL = b"""Service date,Vendor,Project,Line ID,Type,Quantity,Cost,Currency,Contact
2026-11-01,Violet,Search,L1,Service,8000,6740,USD,private@example.invalid
2026-11-02,Violet,Support,L2,Service,10000,1200,USD,private@example.invalid
,,,,Subtotal,,7940,USD,
2026-11-30,Violet,,L3,Credit,,-100,USD,
2026-11-30,Violet,,L4,Tax,,40,USD,
,,,,Total,,7880,USD,
"""


class Ordinary(TestCase):
    def test_conserve(self):
        usage = b'Date\tProject\tModel\tRequests\tTokens\n2026-11-02\tSupport\tAtlas\t10000\t870000'
        for batch in ([BILL],[BILL,BILL,usage],[usage,BILL]):
            r, doc = review(batch)
            self.assertTrue(r['ready'] and r['reconciled'])
            self.assertEqual(r['total'],'7880')
            self.assertIsNone(doc)
            for private in ('Search','Violet','private@','L1'):
                self.assertNotIn(private,json.dumps(r))
        r,_ = review([BILL.replace(b'7880',b'7880.01')])
        self.assertEqual(r['residual'],'-0.01')
        self.assertFalse(r['reconciled'])

    def test_compare_only_compatible_statements(self):
        earlier = BILL.replace(b'2026-11',b'2026-10').replace(b'-100',b'-200').replace(b'7880',b'7780')
        for bills in ([earlier,BILL],[BILL,earlier]):
            self.assertIn('$100 more',review(bills)[0]['detail'])
        for other in (earlier.replace(b'Support',b'Ops'),earlier.replace(b'-10-',b'-11-')):
            self.assertNotIn('total',review([BILL,other])[0])

    def test_remember_and_forget_by_shape(self):
        data = b'Date,List Cost,Billed Cost,Currency\n2026-11-01,900,780,USD'
        r,_ = review([data])
        self.assertFalse(r['ready'])
        self.assertNotIn('total',r)
        r,_ = review([data], {'0':{'amount':'2'}})
        a = r['items'][0]['layout']
        memory = {a['key']:a['value']}
        repeat = b'Billed Cost,Date,List Cost,Currency\n765,2026-12-01,900,USD'
        self.assertEqual(review([repeat],memory=memory)[0]['total'],'765')
        for change in (repeat.replace(b'Billed Cost',b'Amount cents'),repeat.replace(b'USD',b'EUR')):
            self.assertFalse(review([change],memory=memory)[0]['ready'])

    def test_cloud_cost_only(self):
        for name, n in [('aws','45.2'),('azure','45')]:
            r,_ = review([(Path('examples/imports')/(name+'.csv')).read_bytes()])
            self.assertEqual(r['total'],n)
            self.assertFalse(r['reconciled'])
