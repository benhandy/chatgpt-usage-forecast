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

    def preflight(self):
        return self.run_query(op='preflight', raw=json.dumps(self.data))['upload']

    def open_source(self, key, *, valid=True):
        view = self.run_query(op='list', upload=key)
        snapshot = [view['fingerprint'], view['current']] if valid else []
        limits = dict(budget=view['amount'], reserve=0, ceiling=None, exclude=[])
        self.run_query(op='overview', upload=key, snapshot=snapshot,
                       constraints=limits, strategy='fewest')
        return key

    def test_preview_and_failed_open_never_displace_loaded_sources(self):
        active = [self.open_source(self.preflight()) for _ in range(3)]
        opening = self.preflight()
        self.run_query(op='list', upload=opening)
        pending = [self.preflight() for _ in range(8)]
        with self.assertRaises(ValueError):
            self.run_query(op='list', upload=pending[0])
        self.run_query(op='list', upload=opening)
        for _ in range(8):
            key = self.preflight()
            with self.assertRaises(ValueError):
                self.open_source(key, valid=False)
        with self.assertRaises(ValueError):
            self.run_query(op='list', upload=opening)
        for key in active:
            self.assertEqual(self.run_query(op='list', upload=key)['amount'], 7940000000)

    def test_reloads_rotate_least_recently_used_loaded_source(self):
        a, b, c = [self.open_source(self.preflight()) for _ in range(3)]
        self.run_query(op='list', upload=a)
        d = self.open_source(self.preflight())
        with self.assertRaises(ValueError):
            self.run_query(op='list', upload=b)
        for key in (a, c, d):
            self.run_query(op='list', upload=key)
        for _ in range(10):
            self.open_source(self.preflight())

    def test_forget_removes_pending_opening_and_loaded_sources(self):
        active = self.open_source(self.preflight())
        opening = self.preflight()
        self.run_query(op='list', upload=opening)
        for key in (self.preflight(), opening, active):
            self.run_query(op='forget', upload=key)
            with self.assertRaises(ValueError):
                self.run_query(op='list', upload=key)

    def test_expiry_is_from_preflight_even_after_use(self):
        from unittest.mock import patch
        with patch('opportunities.upload.monotonic', return_value=10) as clock:
            a, b, c = [self.preflight() for _ in range(3)]
            clock.return_value = 3609
            self.open_source(a)
            self.run_query(op='list', upload=b)
            fresh = self.preflight()
            clock.return_value = 3610
            for key in (a, b, c):
                with self.assertRaises(ValueError):
                    self.run_query(op='list', upload=key)
            self.open_source(fresh)
