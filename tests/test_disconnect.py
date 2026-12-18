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
