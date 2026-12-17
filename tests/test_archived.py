"""Historical comparisons must not turn into approvals or repricing."""
import copy
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from opportunities.fixtures import demo
from opportunities.service import book
from shadow import archived, portfolio, registry


class ApprovedHistory(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / 'history.db'
        self.view = self.source('2025-07-01')
        self.old = self.source('2025-08-01')
        self.settings = dict(budget=7300000000, reserve=0, ceiling=None, exclude=[])
        actions = {'extract': 'clean', 'triage': 'route'}
        choices = [dict(p, id=r['id'], protected=r['protected']) for r in self.view['rows']
                   for p in r['plans'] if p['action'] == actions.get(r['id'])]
        self.plan = dict(items=choices, net=652000000, fee=120000000, gross=772000000,
                         bill=7288000000, headroom=12000000, breakpoint=12000001,
                         stress={'Slower adoption':459000000, 'Two extra days':600400000,
                                 'More fallbacks':556000000, 'Double setup':532000000},
                         worstHeadroom=-181000000, worstScenario='Slower adoption',
                         protected=3000, routed=8000, skipped=1500, fallbacks=400)

    def source(self, day):
        return dict(book(demo(), day), simulated=False)

    def op(self, op, **kw):
        return portfolio.handle(self.db, self.view, self.settings, 'fewest',
                                self.plan, dict(op=op, **kw), now=1000)

    def approve(self):
        return self.op('approve', token=self.op('preview')['token'])['receipt']

    def test_historical_http_boundary(self):
        from opportunities.service import dispatch
        view = dict(self.view,simulated=True)
        self.view = view
        snapshot = [view['fingerprint'],view['current']]
        request = dict(op='archive',snapshot=snapshot)
        self.assertIsNone(dispatch(self.db,request,view)['saved'])
        receipt = self.approve()
        self.op('rollback',version=1)
        saved = dispatch(self.db,request,view)['saved']
        self.assertEqual(saved['digest'],receipt['digest'])
        follow = dict(request,op='archived-follow',digest=saved['digest'],scenario='matched')
        result = dispatch(self.db,follow,view)
        self.assertEqual(result['planned'],1268000000)
        self.assertEqual(result['variance'],652000000)
        for kwargs in (dict(plan={}),dict(snapshot=[]),dict(digest='other'),dict(raw='{}')):
            with self.assertRaises(ValueError):
                dispatch(self.db,dict(follow,**kwargs),view)
        self.assertEqual(self.op('state')['status'],'none')

    def test_none_on_missing_or_unapproved_database(self):
        self.assertIsNone(archived.load(self.db, self.view))
        self.assertFalse(self.db.exists())
        self.op('preview')
        self.assertIsNone(archived.load(self.db, self.old))

    def test_exact_historical_plan_unchanged_after_aging_and_rollback(self):
        receipt = self.approve()
        self.op('rollback', version=1)
        self.assertEqual(self.old['benefit'], 0)
        before = self.db.read_bytes()
        result = archived.load(self.db, self.old)
        self.assertEqual(result['plan'], self.plan)
        self.assertEqual(result['constraints'], self.settings)
        self.assertEqual(result['digest'], receipt['digest'])
        self.assertEqual(result['strategy'], 'fewest')
        self.assertNotIn('actor', str(result))
        self.assertNotIn('token', str(result))
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(self.op('state')['status'], 'none')

    def test_workspace_revision_currency_source_and_mode_do_not_cross(self):
        self.approve()
        for change in (dict(simulated=True), dict(workspace='other'), dict(source='other'),
                       dict(currency='EUR'), dict(fingerprint='wrong')):
            self.assertIsNone(archived.load(self.db, dict(self.old, **change)))
        corrected = demo()
        corrected['terms']['triage']['routeFee'] += 1
        v = dict(book(corrected, '2025-08-01'), simulated=False)
        self.assertIsNone(archived.load(self.db, v))

    def test_most_recent_matching_approval_only(self):
        self.approve()
        self.op('rollback', version=1)
        self.settings['ceiling'] = 120000000
        last = self.approve()
        self.assertEqual(archived.load(self.db, self.old)['digest'], last['digest'])

    def test_corrupt_or_inconsistent_member_never_returns_a_plan(self):
        self.approve()
        changed = copy.deepcopy(self.old)
        member = next(r for r in changed['rows'] if r['id'] == 'triage')
        member['amount'] += 1
        with self.assertRaises(ValueError):
            archived.load(self.db, changed)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE shadow_events SET receipt='{}' WHERE scope=?",
                       (member['scope'],))
        with self.assertRaises(ValueError):
            archived.load(self.db, self.old)

    def test_corruption_does_not_fall_back_to_a_prior_approval(self):
        self.approve()
        self.op('rollback', version=1)
        last = self.approve()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute('UPDATE shadow_events SET receipt=? WHERE scope=? AND version=?',
                       ('{}', last['spec']['scope'], last['version']))
        with self.assertRaises(ValueError):
            archived.load(self.db, self.old)

    def test_selection_totals_checked_even_with_new_checksums(self):
        receipt = self.approve()
        spec = receipt['spec']
        spec['plan']['net'] += 1
        selection = {k:v for k, v in spec.items() if k not in ('selection', 'current')}
        selection['items'] = [{k:v for k, v in m.items() if k != 'version'} for m in spec['items']]
        spec['selection'] = registry.digest(selection)
        receipt.pop('digest')
        receipt['digest'] = registry.digest(receipt)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute('UPDATE shadow_events SET receipt=? WHERE scope=?',
                       (registry.encode(receipt), spec['scope']))
        with self.assertRaises(ValueError):
            archived.load(self.db, self.view)

    def test_no_fallback_to_more_recent_but_unrelated_revision(self):
        first = self.approve()
        self.op('rollback', version=1)
        next_data = demo()
        next_data['evidence']['revision'] += 1
        self.view = dict(book(next_data, '2025-07-01'), simulated=False)
        later = self.approve()
        self.assertNotEqual(later['digest'], first['digest'])
        self.assertEqual(archived.load(self.db, self.old)['digest'], first['digest'])
        self.assertEqual(archived.load(self.db, self.view)['digest'], later['digest'])
