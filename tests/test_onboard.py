from base64 import b64encode
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from evidence.board_examples import generate
from opportunities.onboard import preview


class Onboard(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)/'examples'
        generate(self.root)
        self.path = self.root/'private/forecast/imports.sqlite3'
        self.file = self.root/'original.json'

    def read(self, case='match', goal=None, attach=False, omit=None):
        paths = sorted((self.root/case).iterdir())
        if attach:
            paths.insert(2,self.file)
        files = [b64encode(p.read_bytes()).decode() for p in paths if p.name != omit]
        return preview(self.path,dict(files=files,next=goal),None if attach else self.file)

    def test_independent_of_order_and_archive_unchanged(self):
        before = self.path.read_bytes()
        result = self.read()
        self.assertEqual(result['outcome'],self.read(attach=True)['outcome'])
        for private in ('ops-support','Support triage','Atlas v4','acct-triage','sim-event','synthetic-post'):
            self.assertNotIn(private,json.dumps(result))
        bill = result['outcome']['bill']
        self.assertEqual(bill['actual'],897440000)
        self.assertIsNone(bill['verifiedSavings'])
        self.assertEqual(bill['outcome']['records'][0]['estimated'],302560000)
        for slow,percent in ((False,75),(True,78)):
            goal = dict(budget=7500000000,goal='budget',slow=slow)
            new = self.read(goal=goal)['outcome']['bill']['outcome']
            self.assertEqual(new['originalTarget'],7640000000)
            self.assertEqual(new['records'][0]['future']['percent'],percent)
        self.assertEqual(before,self.path.read_bytes())
        self.assertEqual(self.read()['outcome'],result['outcome'])

    def test_quality_and_archived_guards(self):
        for case,action in [('demand','review'),('partial','pause'),('critical-dispute','rollback'),
                            ('latency','pause'),('ended','review')]:
            self.assertEqual(self.read(case)['outcome']['bill']['outcome']['records'][0]['verdict'],action)
        self.path = self.root/'absent.sqlite3'
        r = self.read('critical')
        self.assertNotIn('outcome',r)
        self.assertTrue(r['operation']['critical'])
        self.assertFalse(self.path.exists())

    def test_unsupported_categories_and_unmapped_columns_block_expansion(self):
        invoice = self.root/'match/invoice.csv'
        raw = invoice.read_text()
        for kind in ('void','','pending','shipping','other'):
            invoice.write_text(raw.replace(',service,797',','+kind+',797'))
            self.assertNotIn('outcome',self.read())
        invoice.write_text('\n'.join(line+(',£Project' if not i else ',Other')
                                    for i,line in enumerate(raw.splitlines())))
        self.assertNotIn('outcome',self.read())
