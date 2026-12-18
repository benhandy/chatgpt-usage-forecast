"""The validation denominator is previously passing business outcomes."""
import json
import unittest

from evidence.follow import synthetic_validation
from opportunities.engine import evaluate, validate
from opportunities.fixtures import demo


class PairedQuality(unittest.TestCase):
    def setUp(self):
        data = demo()
        self.row = data['evidence']['rows'][0]
        self.terms = data['terms']['triage']
        self.evaluation = synthetic_validation(self.terms['evaluation'], 'sample')
        self.terms['evaluation'] = self.evaluation
        self.pairs = self.evaluation['pairs']

    def run_check(self):
        validate(self.terms)
        return evaluate(self.row, self.terms, '2025-07-01', strict=True)

    def test_equal_scores_hide_an_observed_loss(self):
        self.pairs[0]['base'] = False
        self.pairs[1]['candidate'] = False
        result = self.run_check()
        q = result['quality']
        self.assertEqual((q['base'], q['passed'], q['lost'], q['gained']), (599, 599, 1, 1))
        self.assertTrue(q['legacyPass'])
        self.assertFalse(q['strictPass'])
        self.assertIsNone(q['bound'])
        self.assertIsNone(result['pick'])
        self.assertFalse(result['investigate'])
        self.assertNotIn(self.pairs[1]['id'], json.dumps(result))

    def test_threshold_tracks_baseline_passes_even_when_all_candidates_pass(self):
        for n in (0, 1, 298, 299, 600):
            with self.subTest(n=n):
                for i, pair in enumerate(self.pairs):
                    pair['base'] = i < n
                result = self.run_check()
                q = result['quality']
                self.assertEqual(q['gained'], 600 - n)
                self.assertEqual(result['pick'] is not None, 20 * 99**n <= 100**n)
                if n:
                    self.assertAlmostEqual(q['bound'], 1 - .05**(1/n))
                else:
                    self.assertIsNone(q['bound'])

    def test_sampling_and_fixed_context_are_required(self):
        proof = self.evaluation['validation']
        for key, value in proof.items():
            with self.subTest(key=key):
                self.evaluation['validation'] = dict(proof, **{key: False if value is True else 'different'})
                result = self.run_check()
                self.assertFalse(result['investigate'])
                self.assertFalse(result['quality']['qualified'])
                self.assertIsNone(result['quality']['bound'])
                self.assertIsNone(result['pick'])
                self.assertTrue(result['quality']['legacyPass'])
        del self.evaluation['validation']
        result = self.run_check()
        self.assertTrue(result['investigate'])
        self.assertIsNone(result['quality']['bound'])
        self.assertEqual([p['action'] for p in result['plans']], ['hold'])
        self.assertEqual(result['projection']['net'], 492_000_000)

    def test_evaluation_age_fallback_and_nearest_rank_latency(self):
        self.evaluation['tested'] = '2025-06-01'
        for pair in self.pairs:
            pair.update(candidateMs=351 if pair['fallbackMs'] else 450)
        quality = self.run_check()['quality']
        self.assertEqual((quality['fallbackCount'], quality['latency']), (30, 450))
        self.assertTrue(quality['strictPass'])
        self.pairs[1]['candidateMs'] = 451
        self.assertIn('Latency above ceiling', self.run_check()['quality']['reasons'])
        self.pairs[1]['candidateMs'] = 450
        self.terms['fallbackBps'] = 499
        self.assertIn('Fallback rate differs from paired evidence', self.run_check()['quality']['reasons'])
        self.terms['fallbackBps'] = 500
        for day in ('2025-05-31', '2025-07-02'):
            self.evaluation['tested'] = day
            q = self.run_check()['quality']
            self.assertIsNone(q['bound'])
            self.assertFalse(q['strictPass'])

    def test_bound_needs_minimum_pairs_and_does_not_qualify_a_price(self):
        self.terms['fallbackBps'] = 0
        q = self.run_check()['quality']
        self.assertIsNotNone(q['bound'])
        self.assertFalse(q['strictPass'])
        self.evaluation['pairs'] = self.pairs[:39]
        self.assertIsNone(self.run_check()['quality']['bound'])

    def test_invalid_attestations_and_duplicates_are_rejected(self):
        proof = self.evaluation['validation']
        for invalid in (None, {}, dict(proof, fresh=1), dict(proof, notes='private-marker')):
            self.evaluation['validation'] = invalid
            with self.assertRaises(ValueError):
                self.run_check()
        self.evaluation['validation'] = proof
        self.pairs.append(dict(self.pairs[1]))
        with self.assertRaises(ValueError):
            self.run_check()
