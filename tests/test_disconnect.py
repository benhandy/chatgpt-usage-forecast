import socket
from unittest import TestCase

from dashboard import Handler
from evidence import tables


class DisconnectTests(TestCase):
    def test_only_closed_connections_end_a_preview(self):
        handler = object.__new__(Handler)
        handler.connection, client = socket.socketpair()
        with client, handler.connection, tables.watching(handler._disconnected):
            with tables.limited():
                tables.checkpoint()
                client.sendall(b'x')
                tables.checkpoint()
                self.assertEqual(handler.connection.recv(1), b'x')
            client.close()
            with self.assertRaises(tables.Disconnected), tables.limited():
                tables.checkpoint()
        # A disconnected preview cannot affect the next request.
        with tables.limited():
            tables.checkpoint()

    def test_cancel_does_not_disable_deadlines(self):
        with tables.watching(lambda: False):
            with self.assertRaises(TimeoutError), tables.limited(seconds=-1):
                tables.checkpoint()


class DecodeTests(TestCase):
    def test_lexically_equal_text_keeps_distinct_cell_types(self):
        ledger = b'[{"Amount":"1.234"},{"Amount":1.234},{"Amount":"1.234"}]'
        rows = tables.read(ledger)[0][1]
        self.assertEqual([type(row[0]) for _, row in rows[1:]], [str, tables.Numeric, str])

    def test_reused_strings_still_count_against_row_budget(self):
        with tables.limited():
            with self.assertRaises(tables.Invalid):
                tables.read(b'header,x\n' + b'hello,world\n' * 100032)
