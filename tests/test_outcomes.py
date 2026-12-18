"""Exercise the complete invoice path using a new, temporary approval per test."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from evidence.follow import pair
from evidence.observations import overlaps
from evidence.outcome_examples import approve, invoice
from opportunities import service
from opportunities.upload import Uploads


class OutcomeTest(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)/'proof.sqlite3'
        self.source, _ = pair(strict=True)
        self.open(68)

    def open(self, share):
        self.v, self.saved = approve(self.path, self.source, share)
        self.pool = Uploads()
        received = service.query(self.path, dict(op='preflight', raw=json.dumps(self.source)), uploads=self.pool)
        self.assertEqual(received['saved']['percent'], share)
        self.snapshot = [self.v['fingerprint'], self.v['current']]
        self.token = received['upload']

    def doc(self, name='match'):
        return invoice(name, self.saved['digest'], percent=self.saved['selection']['percent'])

    def compare(self, doc, goal=None, **options):
        request = dict(op='archived-follow', upload=self.token, digest=self.saved['digest'],
                       snapshot=self.snapshot, scenario='upload', raw=json.dumps(doc), **options)
        if goal is not None:
            request['next'] = dict(goal='budget', slow=False, budget=goal)
        result = service.query(self.path, request, uploads=self.pool)
        self.assertIsNone(result['verifiedSavings'])
        return result, result['outcome']['records'][0]

    def test_original_and_goal_preview(self):
        previous = self.path.read_bytes()
        b, r = self.compare(self.doc())
        self.assertEqual((b['planned'], b['actual'], b['variance']), (897440000,897440000,0))
        self.assertEqual((r['expected'], r['estimated'], r['verdict']), (302560000,302560000,'hold'))
        self.assertEqual((r['switched'], r['fallbacks'], r['quality']['count']), (5440,272,600))
        _, d = self.compare(self.doc(), 7500000000)
        self.assertEqual(d['verdict'], 'expand')
        f = d['future']
        self.assertEqual((f['percent'], f['extra'], f['benefit']), (75,560,41440000))
        self.assertEqual((f['current'],f['previous']['bill'],f['bill']), (7537440000,7501920000,7496000000))
        self.assertEqual(self.path.read_bytes(), previous)
        for value in (self.saved['digest'], 'triage', 'ops-support', 'sim-event', 'Atlas'):
            self.assertNotIn(value, d['note'])

    def test_undershoot_and_workspace_are_different(self):
        b, r = self.compare(self.doc('partial'))
        self.assertEqual((b['actual'], b['variance'], r['estimated']), (998080000,100640000,201920000))
        self.assertEqual((r['verdict'],r['percent'],b['outcome']['workspaceVariance']), ('pause',51,98080000))
        self.assertEqual(sum(r['bridge'].values()), b['variance'])

    def test_critical_overrides_dispute_and_unchanged_success_count(self):
        for key in ('critical', 'critical-dispute'):
            b, r = self.compare(self.doc(key), 7500000000)
            self.assertEqual((r['verdict'],r['future']), ('rollback',None))
            q = r['quality']
            self.assertEqual((q['lost'],q['gained'],q['base']), (1,1,q['passed']))
            self.assertEqual(b['variance'] is None, key == 'critical-dispute')
            doc = self.doc(key)
            doc['implemented'] = []
            self.assertEqual(self.compare(doc)[1]['verdict'], 'review')

    def test_evidence_boundaries(self):
        for status, names in [('review', ['mismatch','unlinked','unknown','demand']),
                              ('pause', ['latency','loss','stale','reused','disputed','missing-setup']),
                              ('rollback', ['protected'])]:
            for case in names:
                with self.subTest(case=case):
                    b, r = self.compare(self.doc(case), 7500000000)
                    self.assertEqual((r['verdict'],r['estimated'],r['future']), (status,None,None))
                    if case=='demand':
                        self.assertEqual((b['actual'],b['rows'][0]['volumeAdjusted']), (600000000,600000000))
                        self.assertIsNone(b['variance'])

    def test_omission_is_not_a_free_setup(self):
        doc = self.doc('missing-setup')
        doc['observations'] = []
        b, _ = self.compare(doc)
        self.assertEqual((b['actual'],b['variance'],b['outcome']['workspace']), (None,None,None))

    def test_partial_coverage_retains_independent_cost_only(self):
        doc = self.doc()
        triage = next(r for r in doc['evidence']['rows'] if r['id']=='triage')
        doc['evidence'].update(rows=[triage],statement=triage['amount'])
        doc['lines'] = [r for r in doc['lines'] if r['row']=='triage']
        b, r = self.compare(doc)
        self.assertEqual((r['estimated'],r['future'],b['outcome']['workspace']), (302560000,None,None))

    def test_credit_and_rounding(self):
        for case, delta in [('credit',-45000000),('adjustment',1)]:
            doc = self.doc(case)
            doc['lines'].append(doc['lines'][-1])
            b, r = self.compare(doc)
            self.assertEqual((b['variance'],b['duplicates'],r['estimated']), (delta,1,302560000))
            doc['lines'][-1] = dict(doc['lines'][-1], amount='-1')
            with self.assertRaises(ValueError):
                self.compare(doc)

    def test_correction_only_on_acceptance(self):
        initial = self.doc()
        correction = self.doc('critical')
        correction['evidence']['revision'] += 1
        self.compare(correction, preview=True)
        self.assertEqual(self.compare(initial)[1]['verdict'], 'hold')
        self.assertEqual(self.compare(correction)[1]['verdict'], 'rollback')
        with self.assertRaises(ValueError):
            self.compare(initial, 7500000000)
        self.pool.forget(self.token)
        self.assertNotIn(self.token,self.pool.invoices)
        with self.assertRaises(ValueError):
            self.compare(correction)

    def test_manual_share_and_supersession(self):
        self.path = self.path.with_name('manual.db')
        self.open(67)
        b, r = self.compare(self.doc())
        self.assertEqual((r['plannedPercent'],b['planned'],r['estimated']), (67,903360000,296640000))
        selected = self.saved['selection']
        old = service.dispatch(self.path,dict(op='list',selection=selected),self.v)
        service.dispatch(self.path,dict(op='bundle-pause',version=self.saved['version'],
                         selection=selected,strategy=self.saved['strategy'],constraints=self.saved['constraints'],
                         snapshot=[old['fingerprint'],old['current']]), self.v)
        _, r = self.compare(self.doc('critical'))
        self.assertEqual((r['verdict'],r['quality']['status']), ('review','critical'))

    def test_false_exposure_never_unlocks_a_direction(self):
        for changes in (dict(candidate='Other'),dict(protectedTouched=2001),dict(lostTasks=1),
                        dict(switched=0,returns=0),dict(eligible=7999),dict(action='clean')):
            doc = self.doc('critical')
            doc['observations'][0].update(changes)
            self.assertEqual(self.compare(doc)[1]['verdict'], 'review')

    def test_no_pair_reuse_across_workflows(self):
        observations = dict(first=self.doc()['observations'][0], second=self.doc()['observations'][0])
        terms = dict.fromkeys(observations, self.source['terms']['triage'])
        self.assertEqual(overlaps(terms,observations), {'first','second'})

    def test_preview_is_single_use_and_bound_to_this_upload(self):
        def use(key, action='accept', token=None):
            req = dict(op='archived-follow', upload=token or self.token, digest=self.saved['digest'],
                       snapshot=self.snapshot, scenario='upload', **{action:key})
            return service.query(self.path, req, uploads=self.pool)

        def preview():
            return self.compare(self.doc(), preview=True)[0]['reviewHandle']

        key = preview()
        use(key, 'discard')
        with self.assertRaises(ValueError):
            use(key)
        old, key = preview(), preview()
        with self.assertRaises(ValueError):
            use(old)
        other = self.pool.preflight(json.dumps(self.source))['upload']
        with self.assertRaises(ValueError):
            use(key, token=other)
        bill = use(key)
        self.assertNotIn('reviewHandle', bill)
        with self.assertRaises(ValueError):
            use(key)
