"""Exercise the real client, subprocess protocol, validator and local store."""
import csv
import json
import os
from pathlib import Path
import tempfile
from time import monotonic
import unittest
from unittest.mock import patch

from connected.client import Client, ReviewError, run
from connected.registry import Registry
from connected.service import transaction
from connected.transport import Session


@unittest.skipUnless(os.name == 'posix', 'Owner-only local sources require POSIX')
class TransportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.policy = Path(temp.name) / 'policy.json'
        self.file = self.policy.with_name('april.json')
        rule = dict(kind='credits', period='2025-04', workspaces=['north'],
                    complete_pool=True, metrics='full', file=self.file.name)
        self.write(self.policy, dict(version=1, organization='test', sources={'april': rule}))
        self.args = dict(source='april', period='2025-04')
        examples = Path(__file__).resolve().parents[1] / 'examples'
        with (examples/'daily-credits.csv').open() as source:
            days = [row for row in csv.DictReader(source) if row['date'] < '2025-04-15']
        self.package = dict(version=1, kind='credits', revision=1, through='2025-04-14',
                            payload=dict(plan=json.loads((examples/'plan.json').read_bytes()),
                                         workspaces=[dict(workspace='north', days=days)]),
                            **self.args)
        self.write(self.file, self.package)

    def write(self, path, doc):
        path.write_text(json.dumps(doc))
        path.chmod(0o600)

    def test_real_round_trip_and_disclosure(self):
        with patch.dict(os.environ, {'PYTHONPATH': 'untrusted', 'MODEL_KEY': 'secret-canary'}):
            sources, prepared, current = run(self.policy, **self.args)
        self.assertEqual(sources['sources'][0]['through'], '2025-04-14')
        self.assertEqual(prepared, current)
        self.assertEqual(current['headline'], '$115.20')
        for excluded in ('north', 'policy.json', 'secret-canary', 'april.json', '2025-04-08'):
            self.assertNotIn(excluded, json.dumps([sources, prepared]))
        with Client(self.policy) as c:
            result = c.call('prepare_spend_review', dict(budget='100', **self.args))
            self.assertEqual(result['metrics']['difference']['value'], '15.20')
            self.assertEqual(c.call('get_spend_review', {'review_id': result['review_id']}), result)
            self.assertLess(c.received, 64000)

    def test_initialization_and_safe_request_ids(self):
        session = Session(self.policy)
        with patch('connected.transport.respond') as respond:
            session.receive(b'{"jsonrpc":"2.0","method":"tools/list","id":1}')
            self.assertEqual(respond.call_args.kwargs['error']['code'], -32000)
            session.receive(b'{"jsonrpc":"2.0","method":"ping","id":"sk-test-secret"}')
            self.assertIsNone(respond.call_args.args[0])
            session.receive(b'{"jsonrpc":"2.0","method":"initialize","id":2,"params":{}}')
            self.assertEqual(respond.call_args.kwargs['error']['code'], -32602)
            session.receive(b'{"jsonrpc":"2.0","method":"notifications/initialized"}')
            self.assertEqual(session.phase, 'new')

    def test_cancellation_after_completion(self):
        with Client(self.policy) as c:
            c.sequence += 1
            c.send('ping', {}, c.sequence)
            c.cancel()
            self.assertEqual(c.request('ping', {}), {})

    def test_replacement_and_policy_change_on_open_session(self):
        with Client(self.policy) as c:
            old = c.call('prepare_spend_review', self.args)
            self.package['revision'] += 1
            del self.package['payload']['plan']['overage_price_usd_per_credit']
            self.write(self.file, self.package)
            with self.assertRaisesRegex(ReviewError, 'unavailable'):
                c.call('get_spend_review', {'review_id': old['review_id']})
            fresh = c.call('prepare_spend_review', self.args)
            self.assertNotIn('$115.20', json.dumps(fresh))
            self.assertEqual(fresh['revision'], 2)
            policy = json.loads(self.policy.read_text())
            policy['organization'] = 'other'
            self.write(self.policy, policy)
            with self.assertRaisesRegex(ReviewError, 'unavailable'):
                c.call('list_sources', {})

    def test_invalid_parameters_and_redaction(self):
        with Client(self.policy) as c:
            for args in ({}, {'source': 'april'}, dict(self.args, extra=True),
                         dict(self.args, source='../private'), dict(self.args, source=';whoami'),
                         dict(self.args, source='https://invalid'), dict(self.args, period='2025-13'),
                         dict(self.args, budget=None), dict(self.args, budget=0.1),
                         dict(self.args, budget='1e2'), dict(self.args, budget='10.000'),
                         dict(self.args, budget='42\n'), dict(self.args, source={'alias': 'april'})):
                with self.subTest(args=args), self.assertRaisesRegex(ReviewError, 'invalid_arguments'):
                    c.call('prepare_spend_review', args)
            for source in ('other', 'unregistered'):
                with self.assertRaisesRegex(ReviewError, 'unavailable'):
                    c.call('prepare_spend_review', dict(self.args, source=source))
            with self.assertRaisesRegex(ReviewError, '-32602'):
                c.call('pay_bill', {})
            with self.assertRaisesRegex(ReviewError, '-32601'):
                c.request('resources/list', {})
            with self.assertRaisesRegex(ReviewError, '-32602'):
                c.request('tools/call', dict(name='list_sources', arguments=[]))
            for raw in (b'{"malformed":', b'{"key":1,"key":2}', b'{"key":Infinity}', b'\xff'):
                c.proc.stdin.write(raw + b'\n')
                c.proc.stdin.flush()
                with self.assertRaisesRegex(ReviewError, '-32700'):
                    c.read(None, monotonic() + 3)
            c.proc.stdin.write(b'x'*8192)
            c.proc.stdin.flush()
            with self.assertRaisesRegex(ReviewError, '-32600'):
                c.read(None, monotonic() + 3)
            self.assertEqual(c.proc.wait(timeout=3), 0)

    def test_cancel_while_working_then_reuse_session(self):
        with Client(self.policy) as c:
            # The exclusive write lock holds the worker inside real service work.
            with transaction(Registry(self.policy)):
                c.send('tools/call', dict(name='prepare_spend_review', arguments=self.args), 'active')
                c.send('notifications/cancelled', {'requestId': 'different'})
                with self.assertRaisesRegex(ReviewError, '-32001'):
                    c.call('list_sources', {})
                c.send('notifications/cancelled', {'requestId': 'active'})
                self.assertEqual(c.request('ping', {}), {})
            self.assertEqual(c.call('list_sources', {})['sources'][0]['revision'], 1)
            with transaction(Registry(self.policy)) as (db, _):
                self.assertEqual(db.execute('SELECT COUNT(*) FROM handles').fetchone()[0], 0)
            c.probe()
