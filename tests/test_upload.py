"""An uploaded document is data, never a server path or an instruction."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from opportunities.service import query
from opportunities.fixtures import demo
from opportunities.upload import Uploads


class ImportTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "imports.sqlite3"
        self.files = Uploads()
        self.data = demo()

    def run_query(self, **request):
        return query(self.db, request, uploads=self.files)

    def test_private_preview_is_separate_from_source(self):
        pre = self.run_query(op='preflight', raw=json.dumps(self.data))
        self.assertNotIn('svc-inbox', json.dumps(pre))
        self.assertEqual(pre['amount'], 7940000000)
        self.assertEqual(pre['eligible'], 0)
        key = pre['upload']
        self.assertEqual(self.run_query(op='list')['benefit'], 861000000)
        view = self.run_query(op='list', upload=key)
        self.assertNotIn('actor', view['rows'][0])
        self.assertFalse(view['simulated'])
        self.assertIn('svc-inbox', [r['actor'] for r in self.run_query(op='actors',upload=key)['rows']])
        with self.assertRaises(ValueError):
            self.run_query(op='preview',upload=key,id='triage')
        self.assertFalse(self.db.exists())

    def test_failure_preserves_active_and_forget_invalidates(self):
        key = self.run_query(op='preflight',raw=json.dumps(self.data))['upload']
        for invalid in ('/tmp/evidence.json', '{"prompt":"private-marker"}', '{"a":1,"a":2}', None):
            with self.assertRaises(ValueError) as err:
                self.run_query(op='preflight', raw=invalid)
            self.assertNotIn('private-marker', str(err.exception))
        self.assertEqual(self.run_query(op='list', upload=key)['amount'], 7940000000)
        self.run_query(op='forget',upload=key)
        with self.assertRaises(ValueError):
            self.run_query(op='list',upload=key)
        with self.assertRaises(ValueError):
            self.run_query(op='preflight',path='/etc/file')

    def test_bare_document_no_statement(self):
        data = self.data['evidence']
        del data['statement']
        pre = self.run_query(op='preflight',raw=json.dumps(data))
        self.assertIsNone(pre['totals']['statement_delta'])
        self.assertEqual(pre['eligible'], 0)
