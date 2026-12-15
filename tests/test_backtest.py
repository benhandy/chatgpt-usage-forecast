import unittest
from datetime import date
from fractions import Fraction

from backtest import backtest_report
from forecast import DAY, Plan


class BacktestTests(unittest.TestCase):
    def report_for(self, daily_credits):
        start = date(2024, 2, 27)
        end = start + (len(daily_credits) - 1) * DAY
        plan = Plan(start, end, Fraction(10), Fraction("0.06"), 2)
        return backtest_report(
            plan, ((start + offset * DAY, use) for offset, use in enumerate(daily_credits))
        )

    def test_warnings_are_scored_only_until_overage_is_observed(self):
        # February 29's spike is still unknown at the first replay on February 29.
        report = self.report_for([0, 0, 11, 0, 0])

        self.assertIn("Actual first day above allowance: 2024-02-29", report)
        self.assertIn("| Cycle to date | 7.03 | 0/1 | 0 | 1 | None |", report)
        self.assertIn("3 replay origins · 1 eligible for warning scoring", report)

    def test_warning_on_crossing_day_is_counted_before_its_usage_is_known(self):
        report = self.report_for([4, 6, 1, 0, 0])

        self.assertIn("Actual first day above allowance: 2024-02-29", report)
        self.assertIn("3 replay origins · 1 eligible for warning scoring", report)
        cycle = next(line for line in report.splitlines() if line.startswith("| Cycle to date"))
        self.assertTrue(cycle.endswith("| 1/1 | 0 | 0 | 2024-02-29 |"))

    def test_no_warning_opportunities_if_overage_predates_first_replay(self):
        report = self.report_for([11, 0, 0, 0, 0])

        self.assertIn("3 replay origins · 0 eligible for warning scoring", report)
        cycle = next(line for line in report.splitlines() if line.startswith("| Cycle to date"))
        self.assertTrue(cycle.endswith("| N/A | 0 | 0 | None |"))

    def test_every_origin_is_eligible_when_cycle_finishes_exactly_at_allowance(self):
        report = self.report_for([4, 6, 0, 0, 0])

        self.assertIn("Actual first day above allowance: None", report)
        self.assertIn("3 replay origins · 3 eligible for warning scoring", report)
        cycle = next(line for line in report.splitlines() if line.startswith("| Cycle to date"))
        self.assertTrue(cycle.endswith("| 3/3 | 3 | 0 | 2024-02-29 |"))
