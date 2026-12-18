"""Fictional files for the untrusted table reader."""
import json
import unittest

from evidence import tables


class TextTables(unittest.TestCase):
    def test_quotes_titles_sparse_rows_encodings(self):
        text = 'Novembre\r\n\r\nNom;Prix;Info\r\n"Crème; lait";1,23;"deux\nlignes"\r\nA;-1,23;'
        for encoding in ('utf-8', 'utf-8-sig', 'utf-16', 'cp1252'):
            with self.subTest(encoding=encoding):
                self.assertEqual(tables.read(text.encode(encoding)), [(1, [
                    (1, ['Novembre']), (3, ['Nom', 'Prix', 'Info']),
                    (4, ['Crème; lait', '1,23', 'deux\nlignes']), (6, ['A', '-1,23', ''])])])
        self.assertEqual(tables.read(b'sep=,\rA,B\r,0'), [(1, [(2, ['A', 'B']), (3, ['', '0'])])])
        self.assertEqual(tables.read(b'a\tb\nc,d\te,f')[0][1][1], (2, ['c,d', 'e,f']))

    def test_flat_json_numbers_and_missing_fields(self):
        rows = ['{"id":12345678901234567890,"value":0.000000000001,"note":'
                + json.dumps('["}]') + '}', '{"value":null,"check":false}']
        array = '[' + ','.join(rows) + ']'
        for raw in [array, '{"rows":' + array + '}', '\n'.join(rows)]:
            self.assertEqual(tables.read(raw.encode()), [(1, [
                (1, ['id', 'value', 'note', 'check']),
                (2, ['12345678901234567890', '0.000000000001', '["}]', '']),
                (3, ['', '', '', 'false'])])])

    def test_reject_bad_input_without_echo(self):
        for raw in ['{"private":1,"private":1}', '{"private":NaN}', '{"private":[]}',
                    '{"private":"\\ud800"}', '{"private":1}\nnot JSON',
                    '[' * 5000 + 'private', 'private,a\nx,"unterminated', 'a,b\nprivate,  =1',
                    'a,b\nprivate,-cmd', 'a,b\nprivate,\u202e1', 'private\x00,a',
                    '%PDF-private,1', 'private,a;b\nx,1;2', 'private,' * 128,
                    'private,' + 'a' * 4097]:
            with self.subTest(raw=raw[:20]), self.assertRaises(tables.Invalid) as caught:
                tables.read(raw.encode())
            self.assertNotIn('private', str(caught.exception))

    def test_line_limit(self):
        row = b'1,2\n'
        self.assertEqual(len(tables.read(row * tables.MAX_ROWS)[0][1]), tables.MAX_ROWS)
        with self.assertRaises(tables.Invalid):
            tables.read(row * (tables.MAX_ROWS + 1))
