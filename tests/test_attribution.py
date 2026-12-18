import unittest
import json

from opportunities.attribution import HEADER, compare, charges
from opportunities.service import query, snapshot
from opportunities.upload import Uploads, PreflightError

ROW = "Lab,desk,2,2025-01-10,2025-01-12,USD,Example,API,one,Answer,A,10.125"
BILL = dict(start='2025-01-10', end='2025-01-11', currency='USD', total='11',
            providers=[dict(name='Example',amount='11')], budget='0')


class Reporting(unittest.TestCase):
    def setUp(self):
        self.pool = Uploads()

    def put(self, *rows):
        return self.pool.preflight(','.join(HEADER)+'\n'+'\n'.join(rows))['upload']

    def view(self, key):
        return snapshot(self.pool.read(key), '2025-01-12', False)

    def test_partial(self):
        token = self.put(ROW)
        def link(**kw):
            return query(None, dict(op='link', upload=token, current=None, bill=dict(BILL, **kw)), uploads=self.pool)
        for failure in [dict(currency='CAD'),dict(end='2025-01-12'),dict(total='10'),
                        dict(providers=[dict(name='Alias',amount='11')]),
                        dict(total='10',providers=[dict(name='Example',amount='10')])]:
            self.assertIn('hint',link(**failure))
        result = link()
        self.assertEqual(result['remainder'],875000)
        v = self.view(result['upload'])
        self.assertEqual((v['amount'], v['budget'], v['benefit']), (11000000,0,0))
        self.assertEqual(self.view(token)['amount'],10125000)
        self.assertIsNone(v['rows'][1]['model'])
        self.assertFalse(charges(v, BILL))

    def test_grain(self):
        for case in [(ROW,ROW), (ROW.replace('Answer','=cmd'),), (ROW.replace('Answer','a@b'),),
                     (ROW.replace('10.125','0.0000001'),), (ROW,ROW.replace('Lab','Other'))]:
            with self.assertRaises(PreflightError):
                self.put(*case)

    def test_replacing_statement_invalidates_the_matched_bridge(self):
        evidence = dict(schema='spend-1', workspace='A', source='sample', revision=1,
            recorded='2025-01-16T00:00:00Z', start='2025-01-10', end='2025-01-12', currency='USD',
            rows=[dict(id='one', amount='11', account='account', product='API', provider='Example')])
        original = self.pool.preflight(json.dumps(dict(evidence, statement='11')))['upload']
        self.pool.used(original,'overview')
        for statement, matched in [('11', True), (None, False)]:
            preview = self.pool.preflight(json.dumps(dict(evidence, statement=statement, revision=2)))
            result = query(None, dict(op='link', upload=preview['upload'], current=None,
                                      bill=None, replaces=original), uploads=self.pool)
            self.assertEqual(result['identical'], matched)

    def test_alias_hint(self):
        with self.assertRaises(PreflightError) as caught:
            self.put(ROW.replace('Lab', 'Sensitive Label'))
        self.assertIn('workspace ID', caught.exception.hint)
        self.assertNotIn('Sensitive', caught.exception.hint)

    def test_movement(self):
        v = self.view(self.put(ROW))
        old = ROW.replace('01-10','01-03').replace('01-12','01-05').replace('10.125','12')
        before = self.view(self.put(old))
        self.assertEqual(compare(v,before)['delta'], -1875000)
        for case in [old.replace('Example','example'), old.replace('01-05','01-06'),
                     old.replace('one','two'), old.replace('desk','other'), old.replace('USD','EUR'),ROW]:
            with self.assertRaises(ValueError):
                compare(v,self.view(self.put(case)))
        renamed = compare(v,self.view(self.put(old.replace('Answer','Reply'))))
        self.assertEqual((renamed['unmatched'],renamed['added'],renamed['removed']), (2,10125000,12000000))
        self.assertFalse(renamed['matches'])
