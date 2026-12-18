"""External documents cannot choose the benchmark or turn a projection into an offer."""
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evidence.follow import synthetic_validation
from opportunities import service
from opportunities.fixtures import demo
from opportunities.upload import Uploads


def row(view, key='triage'):
    return next(r for r in view['rows'] if r['id'] == key)


class StrictService(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / 'strict.db'
        self.file = Path(tmp.name) / 'baseline.json'
        self.data = demo()
        self.terms = self.data['terms']['triage']
        self.uploads = Uploads()
        clock = patch('opportunities.service.utc', return_value=datetime(2025,7,1,tzinfo=timezone.utc))
        clock.start()
        self.addCleanup(clock.stop)

    def request(self, op, **fields):
        return service.query(self.db, dict(op=op, **fields), self.file, self.uploads)

    def current(self):
        return service.handle(self.db, {'op':'list'}, self.data, False)

    def test_configured_and_uploaded_sources_enforce_the_same_policy(self):
        raw = json.dumps(self.data)
        self.file.write_text(raw)
        view = self.request('list')
        uploaded = self.request('preflight', raw=raw)
        self.assertEqual(uploaded['eligible'], 2)
        token = uploaded['upload']
        self.assertEqual(view, self.request('list', upload=token))
        self.assertEqual(view, self.current())
        self.assertEqual(view['policy'], 'strict-v1')
        self.assertEqual(view['benefit'], 284_000_000)
        self.assertEqual(row(view)['quality']['lost'], 1)
        self.assertTrue(row(view)['quality']['legacyPass'])
        self.assertEqual(row(view, 'contract')['quality']['criticalCount'], 1)
        self.assertEqual(row(view, 'extract')['pick']['action'], 'clean')
        self.assertFalse(row(view)['investigate'])
        self.assertIsNone(row(view)['pick'])
        legacy = service.query(self.db, {'op':'list'})
        self.assertEqual(legacy['policy'], 'legacy-v1')
        self.assertEqual(legacy['benefit'], 861_000_000)
        self.assertFalse(row(legacy)['quality']['strictPass'])
        self.assertEqual(view['legacyFingerprint'], legacy['fingerprint'])
        self.assertNotEqual(view['fingerprint'], legacy['fingerprint'])
        for extra in ({}, {'upload':token}):
            with self.assertRaises(ValueError):
                self.request('preview', id='triage', **extra)
            with self.assertRaises(ValueError):
                self.request('list', policy='legacy-v1', **extra)
            with self.assertRaises(ValueError):
                self.request('preview', id='extract', snapshot=[legacy['fingerprint'], legacy['current']], **extra)

    def test_unauthorized_route_is_never_a_portfolio_choice_or_member(self):
        self.file.write_text(json.dumps(self.data))
        view = self.request('list')
        fields = dict(strategy='largest', snapshot=[view['fingerprint'], view['current']],
                      constraints=dict(budget=view['budget'], reserve=0, exclude=[], ceiling=None))
        result = self.request('overview', **fields)
        self.assertEqual(result['included']['fee'], 140_000_000)
        for plan in result['plans'].values():
            if plan:
                self.assertEqual(plan['routed'], 0)
        with self.assertRaises(ValueError):
            self.request('bundle-member-preview', id='triage', **fields)
        quote = self.request('bundle-preview', **fields)
        saved = self.request('bundle-approve', token=quote['token'], **fields)
        for item in saved['receipt']['rules']:
            self.assertEqual(item['receipt']['replay']['routed'], 0)

    def test_validation_change_revokes_preview_and_existing_approval(self):
        self.terms['evaluation'] = synthetic_validation(self.terms['evaluation'], 'triage')
        self.file.write_text(json.dumps(self.data))
        quote = self.request('preview', id='triage')
        self.terms['evaluation']['validation']['fresh'] = False
        self.file.write_text(json.dumps(self.data))
        with self.assertRaises(ValueError):
            self.request('approve', id='triage', token=quote['token'])
        self.terms['evaluation']['validation']['fresh'] = True
        self.file.write_text(json.dumps(self.data))
        self.request('approve', id='triage', token=quote['token'])
        self.terms['evaluation']['rubric'] = 'changed'
        self.file.write_text(json.dumps(self.data))
        state = self.request('state', id='triage')
        self.assertEqual(state['status'], 'stale')
        self.assertIsNone(state['receipt'])
        with self.assertRaises(ValueError):
            self.request('approve', id='triage', token=quote['token'])

    def test_economics_only_requires_independent_reproduced_exact_terms(self):
        self.terms.update(evaluation=None, rollout=10)
        r = row(self.current())
        self.assertIsNone(r['quality'])
        self.assertEqual(r['projection']['net'], -40_800_000)
        self.assertFalse(r['investigate'])
        with self.assertRaises(ValueError):
            service.offer(dict(r, pick=r['projection']), 'changed')
        self.terms['independent'] = False
        self.assertIsNone(row(self.current())['projection'])
        self.terms.update(independent=True, fixed=1)
        self.assertIsNone(row(self.current())['projection'])
        self.terms.update(fixed=0, candidateUnits=10**12)
        with self.assertRaisesRegex(ValueError, 'precision'):
            self.current()
