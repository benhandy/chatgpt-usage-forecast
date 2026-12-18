"""Check both scope and accounting authority at the service boundary."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from connected.examples import fixtures, package
from connected.service import call, forget, ingest, transfer
from evidence.examples import template


@skipUnless(os.name == 'posix','Local private POSIX files')
class Service(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = fixtures(self.root)
        self.policy = json.loads(self.path.read_text())

    def save(self):
        self.path.write_text(json.dumps(self.policy))

    def prepare(self,src='april',**extra):
        return call(self.path,'prepare_spend_review',dict(source=src,period='2025-04',**extra))

    def get(self,review):
        return call(self.path,'get_spend_review',dict(review_id=review['review_id']))

    def test_review_and_one_use_tab(self):
        r = self.prepare(budget='150')
        key = r['review_id']
        self.assertEqual(r,self.get(r))
        self.assertEqual(r['metrics']['difference']['value'],'-34.80')
        code = transfer(self.path,'issue',key)
        with self.assertRaises(ValueError):
            transfer(self.path,'pair',key)
        a = transfer(self.path,'pair',code)
        self.assertNotIn(key,json.dumps(a))
        with self.assertRaises(ValueError):
            transfer(self.path,'pair',code)
        opened = transfer(self.path,'accept',a['token'])
        self.assertEqual(opened['review'],a['review'])
        with self.assertRaises(ValueError):
            transfer(self.path,'accept',a['token'])

    def test_changed_file_blocks_stale_acceptance_and_rollback(self):
        old = self.prepare()
        token = transfer(self.path,'pair',transfer(self.path,'issue',old['review_id']))['token']
        path = self.root/'april.json'
        raw = path.read_bytes()
        doc = json.loads(raw)
        del doc['payload']['plan']['overage_price_usd_per_credit']
        path.write_text(json.dumps(doc))
        for action in [lambda:self.get(old), self.prepare, lambda:transfer(self.path,'accept',token)]:
            with self.assertRaises(ValueError):
                action()
        doc['revision'] += 1
        path.write_text(json.dumps(doc))
        self.assertNotIn('overage',self.prepare()['metrics'])
        path.write_bytes(raw)
        with self.assertRaises(ValueError):
            self.prepare()

    def test_deny_scope_and_transfers_after_revocation(self):
        old = self.prepare()
        del self.policy['sources']['april']
        self.save()
        self.assertNotIn('april',json.dumps(call(self.path,'list_sources',{})))
        for action in [lambda:self.get(old),self.prepare,lambda:self.prepare('../north'),
                       lambda:call(self.path,'approve',{}),
                       lambda:call(self.path,'list_sources',{'path':'more'}),
                       lambda:call(self.path,'prepare_spend_review',{'source':'may','period':'2025-04'})]:
            with self.assertRaises(ValueError):
                action()

    def test_receipt_expiry(self):
        with patch('connected.service.time.time',return_value=1000):
            r = self.prepare()
        with patch('connected.service.time.time',return_value=1900), self.assertRaises(ValueError):
            self.get(r)

    def test_pipe_retries_and_forgetting(self):
        rule, doc = package('april')
        del self.policy['sources']['april']['file']
        self.save()
        data = json.dumps(doc).encode()
        first = ingest(self.path,'april',data)
        again = ingest(self.path,'april',data)
        self.assertEqual(first['metrics'],again['metrics'])
        self.assertEqual(first,self.get(first))
        self.assertNotIn(b'start_time',(self.root/'.policy.json.reviews').read_bytes())
        for bad in [data[:-2],data.replace(b'north',b'outside'),data.replace(b'2025-04',b'2025-03')]:
            with self.assertRaises(ValueError):
                ingest(self.path,'april',bad)
        forget(self.path,'april')
        with self.assertRaises(ValueError):
            self.get(first)
        with self.assertRaises(ValueError):
            self.prepare()

    def test_issuer_bridge_and_twins(self):
        r = self.prepare('bridge')
        self.assertEqual(r['status'],'checked')
        self.assertEqual(r['metrics']['charges']['value'],'200')
        self.assertEqual(r['metrics']['due']['value'],'215')
        self.assertNotIn('operator-record',json.dumps(r))
        c = self.prepare('conflict')
        self.assertEqual(c['status'],'disputed')
        self.assertNotIn('due', c['metrics'])
        del self.policy['sources']['bridge']['crosswalk']
        self.save()
        self.assertNotIn('due',self.prepare('bridge')['metrics'])

    def test_spend_projection_redacts_pseudonyms(self):
        self.policy['sources']['usage'] = dict(period='2024-11',kind='spend',workspaces=['demo'],
                                               complete_pool=False,metrics='full')
        self.save()
        doc = dict(version=1,source='usage',kind='spend',revision=1,period='2024-11',
                   through='2024-11-01',payload=template('workflow'))
        a = ingest(self.path,'usage',json.dumps(doc).encode())
        self.assertEqual(a['status'],'reported')
        self.assertNotIn('triage',json.dumps(a))
        self.assertNotIn('due',a['metrics'])

    def test_replacement_during_accept(self):
        from connected.registry import Registry
        r = self.prepare()
        grant = transfer(self.path,'issue',r['review_id'])
        token = transfer(self.path,'pair',grant)['token']
        orig = Registry.load
        def replace_after_read(registry,name):
            snapshot = orig(registry,name)
            (self.root/'april.json').write_bytes(b'{}')
            return snapshot
        with patch.object(Registry,'load',replace_after_read), self.assertRaises(ValueError):
            transfer(self.path,'accept',token)

    def test_idempotent_pipe_does_not_exhaust_handles(self):
        _, doc = package('april')
        del self.policy['sources']['april']['file']
        self.save()
        raw = json.dumps(doc).encode()
        r = ingest(self.path,'april',raw)
        for _ in range(70):
            self.assertEqual(r,ingest(self.path,'april',raw))
        doc['revision'] = 2
        doc['payload']['workspaces'].pop()
        with self.assertRaises(ValueError):
            ingest(self.path,'april',json.dumps(doc).encode())
        self.assertEqual(r,self.get(r))

class BillScope(TestCase):
    def test_scope_is_not_overridden_by_exporter(self):
        from connected.analysis import bill
        from connected.registry import digest
        from base64 import b64encode
        rule, doc = package('bridge')
        del rule['crosswalk']
        for name in ('Workspace', 'Workspace ID', 'Workspace_ID', 'WorkspaceId', 'Workspace Name'):
            for other in ('north', 'south', 'North', ''):
                raw = (f'{name},Invoice ID,Line ID,Service date,Type,Amount,Currency\n'
                       'north,7,1,2025-04-03,Service,9,USD\n'
                       f'{other},7,2,2025-04-03,Service,2,USD\n'
                       'north,7,,2025-04-03,Current charges,11,USD\n').encode()
                doc['payload'].update(file=b64encode(raw).decode(),sha256=digest(raw))
                result = bill(doc,rule)
                self.assertEqual(bool(result['metrics']),other == 'north',name)

    def test_gap_includes_only_safe_printed_coordinates(self):
        import base64
        from benchmark.workbook import workbook
        from connected.analysis import bill
        from connected.registry import digest
        rule, doc = package('bridge')
        del rule['crosswalk']
        raw = workbook({
            'Private name': [['Invoice ID', 'Type', 'Currency', 'Amount', 'Service date'],
                             ['ID-2', 'Service', 'USD', '23', '2025-04-04']],
            'Private total': [['Invoice ID', 'Type', 'Currency', 'Amount'], ['ID-2', 'Total', 'USD', '23.01']],
        })
        doc['payload'].update(file=base64.b64encode(raw).decode(), sha256=digest(raw))
        result = bill(doc, rule)
        self.assertEqual(result['metrics']['gap']['value'], '-0.01')
        self.assertIn('Sheet 2 · row 2 · printed total $23.01', result['facts'])
        self.assertNotIn('Private', json.dumps(result))

        # The primary gap is the most local failing control. Point to it
        # even if the invoice also contains several other disagreements.
        raw = b'Type,Project,Service date,Amount,Currency\n' + b''.join(
            f'Service,{key},2025-04-04,10,USD\nSubtotal,{key},,1,USD\n'.encode()
            for key in 'ABCD')
        doc['payload'].update(file=base64.b64encode(raw).decode(), sha256=digest(raw))
        result = bill(doc, rule)
        self.assertIn('Row 9 · printed group subtotal $1', result['facts'])
