import sqlite3
from contextlib import closing
import unittest
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import dashboard
from lab import blind
from operations import get, put, sync, transaction


class Integrity(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'data.db'

    def test_reader_releases_writer_and_late_response_cannot_publish(self):
        args = Namespace(demo=True,api=False,as_of=None)
        first = dashboard.load(args)
        second = dashboard.load(args, True)

        def slow():
            with closing(sqlite3.connect(self.path, timeout=0)) as check:
                check.execute('BEGIN IMMEDIATE')
            sync(self.path, lambda: second, lambda w, db: 'newer')
            return first

        with self.assertRaisesRegex(ValueError, 'superseded'):
            sync(self.path, slow, lambda w, db: 'older')
        with transaction(self.path) as db:
            self.assertEqual(get(db, 'snapshot')['values'], list(map(str, second.values)))
            self.assertIsNone(get(db, 'status')['error'])

    def test_old_blind_cases_explicitly_refuse_reconstruction(self):
        token = 'a' * 32
        with transaction(self.path) as db:
            put(db, token, dict(seed=2, company=0, month=1, cutoff=8, engine='hold'))
        with self.assertRaisesRegex(ValueError, 'version'):
            blind.access(self.path, dict(token=token, op='reopen'))

    def test_reopen_uses_frozen_receipt(self):
        draw = blind.begin(self.path)
        req = dict(token=draw['token'], op='commit', choice='hold', delay=0)
        receipt = blind.access(self.path, req)
        with patch.object(blind, 'reveal', side_effect=AssertionError('recalculated')):
            self.assertEqual(receipt, blind.access(self.path, dict(req, op='reopen')))
        with patch.object(blind, 'version', return_value='changed'):
            with self.assertRaisesRegex(ValueError, 'version'):
                blind.access(self.path, dict(req, op='reopen', delay=2))

    def test_identical_work_cannot_return_other_statement(self):
        work = dashboard.load(Namespace(demo=True, api=False, as_of=None))

        def slow():
            sync(self.path, lambda: work, lambda w, db: 'other', context='other')
            return work

        with self.assertRaisesRegex(ValueError, 'superseded'):
            sync(self.path, slow, lambda w, db: 'own', context='own')
