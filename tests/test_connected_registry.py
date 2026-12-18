import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from connected.registry import Registry


@skipUnless(os.name == 'posix', 'Private POSIX directory required')
class RegistryTest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'policy.json'
        self.rule = dict(kind='bill', period='2025-04', metrics='full', complete_pool=False,
                         workspaces=['north'], file='april.json')
        self.source = self.path.with_name('april.json')
        self.body = json.dumps(dict(version=1, kind='bill', period='2025-04', source='bill',
                                    revision=1, through='2025-04-30', payload={})).encode()
        self.source.write_bytes(self.body)
        self.source.chmod(0o600)

    def register(self):
        self.path.write_text(json.dumps(dict(version=1, organization='org', sources={'bill':self.rule})))
        self.path.chmod(0o600)
        return Registry(self.path)

    def test_only_a_named_private_source(self):
        registry = self.register()
        self.assertEqual(registry.load('bill')[0]['through'], '2025-04-30')
        with self.assertRaises(ValueError):
            registry.load('bill', self.body)
        self.source.chmod(0o644)
        with self.assertRaises(ValueError):
            registry.load('bill')
        self.source.unlink()
        self.source.symlink_to(self.path)
        with self.assertRaises(OSError):
            registry.load('bill')

    def test_no_other_scope_or_implicit_permission(self):
        for name in ('../april.json','/tmp/test','https://example.invalid/','policy.json'):
            self.rule['file'] = name
            with self.assertRaises(ValueError):
                self.register()
        del self.rule['file']
        registry = self.register()
        self.assertEqual(registry.load('bill', self.body)[0]['revision'], 1)
        for bad in [self.body.replace(b'04-30', b'05-01'), self.body.replace(b'bill"', b'other"'),
                    self.body.replace(b'"revision": 1', b'"revision": 1, "revision": 1')]:
            with self.assertRaises(ValueError):
                registry.load('bill', bad)
