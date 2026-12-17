import unittest
from opportunities.fixtures import demo
from opportunities.engine import price


class Economics(unittest.TestCase):
    def setUp(self):
        self.data = demo()
        self.row = self.data['evidence']['rows'][0]
        self.model = self.data['terms'][self.row['id']]

    def test_fallback_and_setup(self):
        plan = price(self.row, self.model, 'route')
        self.assertEqual((plan['routed'], plan['fallbacks']), (8000, 400))
        self.assertEqual((plan['before'], plan['after'], plan['net']),
                         (1200000000, 608000000, 492000000))
        self.model['routeFee'] = 700000000
        self.assertEqual(price(self.row, self.model, 'route')['net'], -108000000)

    def test_included_and_overlap(self):
        self.model.update(pool=200000, fixed=3200000000, routeFee=140000000)
        self.assertEqual(price(self.row, self.model, 'route')['net'], -140000000)
        self.row.update(duplicates=1000, overlap=1000)
        both = price(self.row, self.model, 'both')
        self.assertEqual((both['skipped'], both['routed'], both['fallbacks']), (1000,7000,350))

    def test_quality_guard(self):
        from opportunities.engine import evaluate
        self.model['evaluation']['pairs'][0]['critical'] = True
        result = evaluate(self.row, self.model, '2025-07-01')
        self.assertIsNone(result['pick'])
        self.assertIn('Critical failure', result['reasons'])
