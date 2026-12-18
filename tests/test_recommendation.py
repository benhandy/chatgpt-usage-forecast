"""Server and archive boundaries of the automatic and manual workflow paths."""
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from evidence.follow import synthetic_validation
from opportunities import service
from opportunities.fixtures import demo


class RecommendationTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'review.db'
        self.data = demo()
        t = self.data['terms']['triage']
        t['evaluation'] = synthetic_validation(t['evaluation'], 'triage')
        self.v = dict(service.book(self.data, '2025-07-01', strict=True), simulated=True)
        self.settings = dict(budget=7640000000, reserve=0, ceiling=None, exclude=[])
        self.pref = dict(goal='budget', slow=False, explicit=True)

    def call(self, op, **fields):
        return service.dispatch(self.path, dict(op=op, **fields), self.v)

    def results(self, key=None, **updates):
        args = dict(id=key, constraints=self.settings, preference=self.pref,
                    snapshot=[self.v['fingerprint'], self.v['current']])
        return self.call('advice', **dict(args, **updates))['decisions']

    def review(self, percent=None):
        a = self.results('triage')[0]
        basis = dict(preference=self.pref, constraints=self.settings, proof=a['proof'])
        sel = dict(id='triage', action='route', percent=percent or a['choice']['percent'],
                   base=self.v['fingerprint'], basis=basis)
        scoped = self.call('list', selection=sel)
        self.assertEqual(scoped['recommendation'], a)
        return deepcopy(dict(selection=sel, constraints=self.settings, strategy='largest',
                             snapshot=[scoped['fingerprint'], scoped['current']]))

    def test_same_choice_on_different_objectives_has_distinct_receipts(self):
        self.settings['budget'] = 7300000000
        first = self.review()
        self.pref['goal'] = 'savings'
        second = self.review()
        quote = self.call('bundle-preview', **first)
        self.assertNotEqual(first['snapshot'], second['snapshot'])
        self.assertEqual(first['selection']['percent'], second['selection']['percent'])
        with self.assertRaises(ValueError):
            self.call('bundle-approve', **second, token=quote['token'])
        self.call('bundle-approve', **first, token=quote['token'])
        self.v = dict(service.book(self.data, '2025-08-01', strict=True), simulated=True)
        saved = self.call('archive', snapshot=[self.v['fingerprint'], self.v['current']])['saved']
        self.assertEqual(saved['selection'], first['selection'])
        with self.assertRaises(ValueError):
            self.call('list', selection=first['selection'])

    def test_bound_settings_and_manual_exploration(self):
        self.assertEqual(self.results()[0], self.results('triage')[0])
        self.assertEqual(self.results()[0]['choice']['percent'], 68)
        manual = self.review(17)
        self.assertEqual(self.call('bundle-preview', **manual)['spec']['plan']['net'], 640000)
        self.pref['slow'] = True
        slow = self.review()
        self.assertEqual(slow['selection']['percent'], 91)
        for field, value in [('budget', 0), ('exclude', ['triage']), ('ceiling', 0)]:
            altered = deepcopy(slow)
            altered['constraints'][field] = value
            with self.assertRaises(ValueError):
                self.call('bundle-preview', **altered)
            altered['selection']['basis']['constraints'][field] = value
            with self.assertRaises(ValueError):
                self.call('list', selection=altered['selection'])
        slow['selection']['basis']['preference']['slow'] = False
        with self.assertRaises(ValueError):
            self.call('list', selection=slow['selection'])

    def test_unreconciled_statement_never_claims_budget_fit(self):
        self.data['evidence']['statement'] = '8150'
        self.v = dict(service.book(self.data, '2025-07-01', strict=True), simulated=True)
        self.settings['budget'] = 7990000000
        answer = self.results('triage')[0]
        self.assertEqual((answer['status'], answer['reason']), ('keep', 'evidence'))

    def test_invalid_inputs_and_no_budget(self):
        for fields in [dict(snapshot=[]), dict(price=0), dict(preference=dict(self.pref, slow=1)),
                       dict(preference=dict(goal='savings', slow=False, explicit=False)),
                       dict(constraints=dict(self.settings, exclude=['fabricated']))]:
            with self.assertRaises(ValueError):
                self.results(**fields)
        self.data['budget'] = None
        self.v = dict(service.book(self.data, '2025-07-01', strict=True), simulated=True)
        self.settings['budget'] = self.v['amount']
        self.assertEqual(self.results()[0]['status'], 'keep')
        self.pref.update(goal='savings', explicit=False)
        self.assertEqual(self.results()[0]['status'], 'save')
        self.assertIsNone(self.results()[0]['target'])

    def test_quote_handles_do_not_cross_uploads_or_survive_clear(self):
        from evidence.follow import pair
        from opportunities.upload import Uploads
        import json
        uploads = Uploads()

        def send(op, **fields):
            return service.query(self.path, dict(op=op, **fields), uploads=uploads)

        raw = json.dumps(pair(strict=True)[0])
        def open_file():
            key = send('preflight', raw=raw)['upload']
            view = send('list', upload=key)
            return dict(upload=key, snapshot=[view['fingerprint'], view['current']],
                        constraints=self.settings, strategy='largest')

        first, other = open_file(), open_file()
        for action in ('bundle-', 'bundle-member-', ''):
            args = {} if action == 'bundle-' else {'id': 'triage'}
            def scoped(fields):
                return dict(fields, **args) if action else dict(upload=fields['upload'], **args)
            quoted = send(action + 'preview', **scoped(first))
            with self.assertRaises(ValueError):
                send(action + 'approve', token=quoted['token'], **scoped(other))
        handle = send('bundle-preview', **first)['token']
        send('forget', upload=first['upload'])
        self.assertNotIn(first['upload'], uploads.quotes)
        with self.assertRaises(ValueError):
            send('bundle-approve', token=handle, **open_file())
        own = send('bundle-preview', **other)
        cancelled = send('bundle-preview', **other)
        send('discard-quote', upload=other['upload'], token=cancelled['token'])
        with self.assertRaises(ValueError):
            send('bundle-approve', token=cancelled['token'], **other)
        send('bundle-approve', token=own['token'], **other)
