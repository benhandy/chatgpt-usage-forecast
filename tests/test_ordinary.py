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

    def test_ambiguous_summary_and_currency(self):
        for heading in ('Type,Description','Line ID,Name'):
            r,_ = review([(heading+',Amount,Currency\nService,Usage,9.12,USD\n,Total,9.12,USD').encode()])
            self.assertEqual(r['total'],'9.12')
            self.assertTrue(r['reconciled'])
        r,_ = review([b'Type,Cost in USD,Currency\nService,9.12,EUR'])
        self.assertFalse(r['ready'])
        r,_ = review([b'Type,Requests,Cost,Currency\nService,9,9.12,USD\nTotal,,9.12,USD'])
        self.assertFalse(r['reconciled'])

    def test_distinct_exports_and_scope(self):
        h,a,b,*_ = BILL.splitlines(True)
        self.assertEqual(review([h+a,h+b])[0]['total'],'7940')
        self.assertNotIn('total',review([h+a,h+a.replace(b'L1',b'L7')])[0])
        for field in (b'Account ID',b'Project ID',b'Model',b'Workflow'):
            first = b'Type,Period,Provider,'+field+b',Amount,Currency\nService,2026-10,P,a,1,USD\nTotal,,,,1,USD'
            second = first.replace(b'2026-10',b'2026-11').replace(b',a,',b',b,')
            self.assertNotIn('total',review([first,second])[0])

    def test_notes_are_never_accounting_labels(self):
        r,_ = review([b'Line ID,Amount,Currency,Notes\na,9.12,USD,One\nb,9.12,USD,Total'])
        self.assertEqual(r['total'],'18.24')
        self.assertFalse(r['reconciled'])
        for label in (b'Amount due',b'Subtotal for November'):
            r,_ = review([b'Type,Description,Amount,Currency\nService,usage,9.12,USD\n,'+label+b',9.12,USD'])
            self.assertEqual(r['total'],'9.12')

    def test_options_match_final_after_deduplication(self):
        data = b'Line ID,Amount,Cost,Currency\na,9,8,USD\na,9,8,USD'
        q = review([data])[0]['items'][0]['question']
        for option in q['options']:
            r,_ = review([data],{'0':{'amount':option['value']}})
            self.assertTrue(option['detail'].startswith(r['title']+' in rows'))
        for amount in (b'Amount (%)',b'Amount ($)'):
            r,_ = review([b'Type,'+amount+b',Currency\nService,7,EUR'])
            self.assertFalse(r['ready'])

    def test_saved_layout_is_never_authority(self):
        data = b'Type,Amount,Cost,Currency,Notes\nService,11,10,USD,N\nTotal,11,11,USD,N'
        a = review([data],{'0':{'amount':'1'}})[0]['items'][0]['layout']
        valid = data.replace(b'Amount,Cost',b'Cost,Amount').replace(b'11,10',b'10,11')
        for doc in (valid,data.replace(b'Notes',b'Project ID'),data.replace(b'11,10',b'-11,10'),
                    data.replace(b'11,11',b'10,10')):
            r,_ = review([doc],memory={a['key']:a['value']})
            self.assertEqual(r['ready'],doc == valid)

    def test_single_dominant_source_line_handles_private_columns(self):
        r,_ = review([BILL])
        self.assertEqual(r['driver']['amount'],'$6,740')
        self.assertEqual(r['driver']['row'],2)
        self.assertIn('85% of $7,940', r['driver']['reason'])
        self.assertNotIn('private',str(r))

    def test_explicit_units_identifiers_and_operational_precedence(self):
        r,_ = review([b'Type,Amount,Unit,Currency\nService,1245,cents,USD\nTotal,1245,cents,USD'])
        self.assertEqual(r['total'],'12.45')
        r,_ = review([b'Service date,Vendor,Line ID,Amount,Currency\n2026-11-01,P,1,100,USD\n,,Total,100,USD'])
        self.assertEqual(r['total'],'100')
        r,_ = review([b'Case ID,Baseline Pass,Candidate Pass,Critical,Amount,Currency\nABC,true,false,true,20,USD'])
        self.assertNotIn('total',r)
        self.assertTrue(r['operation']['critical'])
        self.assertFalse(review([b'[{"amount":null,"currency":null}]'])[0]['ready'])

    def test_uncomparable_windows_and_reporting_bases(self):
        h = b'Type,Provider,Date,Invoice ID,Amount,Currency\n'
        old = h+b'Service,B,2026-10,A,120,USD\nTotal,,,A,120,USD'
        for change in (old.replace(b'-10',b'-11'), old.replace(b'-10',b'-11-01').replace(b',A,',b',B,')):
            self.assertNotIn('total', review([old,change])[0])
        reported = review([old.replace(b'Amount',b'List price')])[0]
        self.assertFalse(reported['reconciled'])
        self.assertIn('November 2026', review([b'Period start,Period end exclusive,Amount,Currency\n2026-11,2026-12,135,USD'])[0]['caption'])
        offset = old.replace(b'2026-10',b'2026-11-30T19:00:00-05:00')
        utc = old.replace(b'2026-10',b'2026-12-01T00:00:00Z').replace(b',A,',b',B,')
        self.assertNotIn('total',review([offset,utc])[0])

    def test_time_budget_resets(self):
        from evidence.tables import limited
        with self.assertRaises(TimeoutError), limited(-1):
            review([BILL])
        self.assertTrue(review([BILL])[0]['ready'])

    def test_critical_reference_is_a_coordinate_only(self):
        r,_ = review([b'Case ID,Baseline pass,Candidate pass,Critical\nprivate-case,true,false,true'])
        self.assertIn('quality row 2',r['operation']['detail'])
        self.assertNotIn('private-case',str(r))

    def test_minor_units_cannot_bleed_across_rows_or_labels(self):
        data = b'Type,Amount,Unit,Currency\nService,1245,minor unit,USD\nTotal,1245,minor unit,USD'
        self.assertEqual(review([data])[0]['total'],'12.45')
        for u in (b'US cents', b'USD cents', b''):
            self.assertFalse(review([data.replace(b'minor unit',u,1)])[0]['ready'])
        self.assertFalse(review([b'Type,Amount,Currency,Invoice ID,Invoice Number\nService,10,USD,X,A\nService,5,USD,X,B\nTotal,15,USD,X,A'])[0]['ready'])

    def test_quality_revisions_preserve_hazard_only(self):
        data = b'Case ID,Baseline pass,Candidate pass,Critical\nc1,true,false,true'
        for other in (data.replace(b',',b'\t'),data.replace(b'true,false',b'false,true')):
            op = review([data,other])[0]['operation']
            self.assertTrue(op['critical'])
            self.assertIn('counts are withheld',str(op))
            self.assertNotIn('2 valid pairs',str(op))
