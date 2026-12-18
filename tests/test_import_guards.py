"""Boundary cases from the independent import challenge."""
import json
import unittest
from unittest.mock import patch

from evidence import tables
from evidence.ordinary import review


class ImportGuards(unittest.TestCase):
    def test_padding_counted_across_files(self):
        sparse = json.dumps([{'a':1}]*7 + [{'a':1,'b':2,'c':3}]).encode()
        with patch.object(tables, 'MAX_CELLS', 40), tables.limited():
            tables.read(sparse)
            with self.assertRaises(tables.Invalid):
                tables.read(sparse)
