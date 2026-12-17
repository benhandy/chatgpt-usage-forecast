import unittest
from decisions.optimizer import calendar_cost, rank


class Parity(unittest.TestCase):
    def test_delay_expiry_and_harm(self):
        self.assertEqual([1000-calendar_cost(1000, 40, 50, d, 29)
                          for d in (25, 28, 30)], [150, 30, 0])
        self.assertEqual(calendar_cost(1000, 20, 50, 28, 28), 1030)

    def test_fewer_actions_win_on_equal_exposure(self):
        self.assertLess(rank(dict(gap=0, actions=[], burden=0, cost=200)),
                        rank(dict(gap=0, actions=['skip'], burden=1, cost=100)))
