"""Shared registry primitives have no nested transaction or hidden commit."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from operations import transaction
from shadow import registry
from test_shadow import sample


class SharedWriter(unittest.TestCase):
    def test_abort_preserves_prior_rule_and_version(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'rules.db'
            spec = sample()
            scope = spec['scope']
            quote = registry.preview(path, spec)
            active = registry.approve(path, spec, quote['token'])
            with self.assertRaisesRegex(ValueError, 'abort'):
                with transaction(path) as db:
                    registry.transition(db, scope, 1, 'pause', spec['evidence'], registry.clock(None))
                    self.assertEqual(registry.latest(db, scope)[2], 'paused')
                    raise ValueError('abort')
            self.assertEqual(registry.state(path, scope), active)
