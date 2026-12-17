import sqlite3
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
            with sqlite3.connect(self.path, timeout=0) as check:
                check.execute('BEGIN IMMEDIATE')
            sync(self.path, lambda: second, lambda w, db: 'newer')
            return first

        with self.assertRaisesRegex(ValueError, 'superseded'):
            sync(self.path, slow, lambda w, db: 'older')
        with transaction(self.path) as db:
            self.assertEqual(get(db, 'snapshot')['values'], list(map(str, second.values)))
            self.assertIsNone(get(db, 'status')['error'])
