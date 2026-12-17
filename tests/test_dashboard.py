"""Exercise loopback HTTP policies without opening a socket."""
import io
import json
import unittest
from argparse import Namespace
from unittest.mock import Mock, patch

from dashboard import Dashboard, Handler


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.server = object.__new__(Dashboard)
        self.server.host = '127.0.0.1:8765'
        self.server.args = Namespace(demo=True, api=False, as_of=None)
        self.server.refresh()

    def request(self, path, *, host=None, origin=None, body=None, method="POST", encoding="identity"):
        host = host or self.server.host
        origin = origin or "http://" + self.server.host
        payload = body if isinstance(body,bytes) else json.dumps(body or {}).encode()
        headers = (f"{method} {path} HTTP/1.0\r\nHost: {host}\r\nOrigin: {origin}\r\n"
                   f"Accept-Encoding: {encoding}\r\nContent-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n")
        request = Mock()
        request.makefile.return_value = io.BytesIO(headers.encode()+payload)
        Handler(request, ('127.0.0.1', 12345), self.server)
        result = b''.join(c.args[0] for c in request.sendall.call_args_list)
        return int(result.split()[1]), result.split(b'\r\n\r\n',1)[1]

    def test_demo_screens_identify_the_product_and_keep_the_mark(self):
        for route in ('/', '/june', '/lab', '/inbox'):
            with self.subTest(route=route):
                code, body = self.request(route, method='GET')
                self.assertEqual(code, 200)
                self.assertIn(b'<title>yawn.spend', body)
                self.assertIn(b'src="/mark.svg"', body)
                self.assertIn(b'yawn.spend</a', body)

    def test_post_requires_expected_host_and_origin(self):
        self.assertEqual(self.request('/load', host='wrong')[0], 403)
        self.assertEqual(self.request('/load', origin='https://example.org')[0], 403)
        self.assertEqual(self.request('/../forecast.py', method='GET')[0], 404)
        self.assertEqual(self.request('/', method='GET')[0], 200)

    def test_load_refresh_and_reject_stale_request(self):
        code, body = self.request('/load')
        self.assertEqual(code, 200)
        data = json.loads(body)
        self.assertEqual(data['projected'], '115.20')
        request = dict(version=data['version'], settings={'wait': 7, 'target': '360'})
        code, body = self.request('/model', body=request)
        self.assertEqual(json.loads(body)['planned'], '28.80')
        self.assertEqual(self.request('/refresh')[0], 200)
        self.assertEqual(self.request('/model', body=request)[0], 409)

    def test_failed_refresh_never_returns_previous_data(self):
        with patch('dashboard.load', side_effect=ValueError('Missing credits')):
            self.assertEqual(self.request('/refresh')[0], 400)
        self.assertEqual(self.request('/load')[0], 503)
        self.assertEqual(self.request('/refresh')[0], 200)

    def test_replay_is_demo_only_and_validates_origin(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            self.server.db_path = Path(tmp)/'demo.sqlite3'
            self.assertEqual(self.request('/replay', origin='https://example.org')[0], 403)
            self.assertEqual(self.request('/replay', body={'op': 'import'})[0], 400)
            code, body = self.request('/replay')
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(body)['metrics']['spend'], 960000)
            self.server.args.demo = False
            self.assertEqual(self.request('/replay')[0], 404)

    def test_lab_policy(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            self.server.db_path = Path(tmp)/'forecast/demo.sqlite3'
            self.assertEqual(self.request('/stress',origin='https://example.org')[0],403)
            self.assertEqual(self.request('/stress',body={'op':'begin'})[0],200)
            self.server.args.demo = False
            self.assertEqual(self.request('/stress',body={'op':'begin'})[0],404)

    def test_inbox_is_local_and_explicit(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            self.server.db_path = Path(tmp)/'forecast/demo.sqlite3'
            query = {'op':'list'}
            self.assertEqual(self.request('/opportunities',origin='https://example.org',body=query)[0],403)
            self.assertEqual(self.request('/opportunities',body=query)[0],200)
            self.assertEqual(self.request('/opportunities',body=dict(op='preview',id='shared'))[0],400)
            self.server.args.demo = False
            self.assertEqual(self.request('/opportunities',body=query)[0],404)

    def test_compression_preserves_scope_and_uses_only_current_book(self):
        import gzip
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts.benchmark import generate

        with TemporaryDirectory() as tmp:
            self.server.db_path = Path(tmp)/'demo.sqlite3'
            file = Path(tmp)/'scenario.json'
            self.server.args.opportunities = file
            generate(file, 500, 25)
            def read(op='list',encoding='gzip'):
                status, data = self.request('/opportunities',body={'op':op},encoding=encoding)
                self.assertEqual(status,200)
                return data
            compressed = read()
            original = json.loads(gzip.decompress(compressed))
            self.assertEqual(original,json.loads(read(encoding='identity')))
            self.assertEqual(compressed,read(encoding='br, GZip'))
            self.assertNotIn('actor',original['rows'][0])
            self.assertIn('actor',json.loads(read('actors'))['rows'][0])
            self.assertEqual(400,self.request('/opportunities',body=b'{"op":"actors","op":"list"}')[0])
            data = json.loads(file.read_text())
            data['budget'] += 1
            file.write_text(json.dumps(data))
            updated = json.loads(gzip.decompress(read()))
            self.assertNotEqual(original['fingerprint'],updated['fingerprint'])
            file.write_text('{}')
            self.assertEqual(400,self.request('/opportunities',body={'op':'list'},encoding='gzip')[0])

    def test_import_isolation_stale_evidence_and_redaction(self):
        import tempfile
        from pathlib import Path
        from opportunities.fixtures import demo
        with tempfile.TemporaryDirectory() as tmp:
            self.server.db_path = Path(tmp)/'demo.sqlite3'
            file = Path(tmp)/'spend.json'
            self.server.args.opportunities = file
            data = demo()
            file.write_text(json.dumps(data))
            code, raw = self.request('/opportunities', body={'op':'list'})
            self.assertEqual(code, 200)
            self.assertNotIn(b'svc-inbox', raw)
            self.assertFalse(json.loads(raw)['simulated'])
            data['evidence']['rows'][0]['prompt'] = 'redaction-test'
            file.write_text(json.dumps(data))
            code, raw = self.request('/opportunities', body={'op':'list'})
            self.assertEqual(code, 400)
            self.assertNotIn(b'redaction-test', raw)
            self.server.args.demo = False
            self.assertEqual(self.request('/inbox', method='GET')[0],404)

    def test_intake_is_same_origin_stateless_and_demo_gated(self):
        from pathlib import Path
        server = self.server
        server.db_path = Path("unused")
        del server.work
        _, csv = self.request('/charges.csv', method='GET')
        body = dict(kind="csv", raw=csv.decode())
        self.assertEqual(json.loads(self.request('/intake', body=body)[1])['total'], '247.75')
        self.assertFalse(hasattr(server, 'work'))
        self.assertFalse(hasattr(server, 'uploads'))
        self.assertEqual(403, self.request('/intake', body=body, origin='https://example.org')[0])
        for raw in (b'{"sensitive":1,"sensitive":2}', b'\xff'):
            status, reply = self.request('/intake', body=raw)
            self.assertEqual(400, status)
            self.assertNotIn(b'sensitive', reply)
        self.assertTrue(json.loads(self.request('/opportunities', body=dict(op='list', upload='gone'))[1])['expired'])
        for route in ('/home', '/workspace', '/demo', '/home/vitrine.js',
                      '/home/geometry.js', '/home/trail.js', '/home/glass.webp', '/home/interior.webp', '/charges.csv'):
            self.assertEqual(200, self.request(route, method='GET')[0])
            server.args.demo = False
            self.assertEqual(404, self.request(route, method='GET')[0])
            server.args.demo = True
        server.args.demo = False
        for path in ('/intake', '/example-data'):
            self.assertEqual(404, self.request(path, body=body)[0])
