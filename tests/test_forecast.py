import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, timedelta
from decimal import Decimal
from email.message import Message
from fractions import Fraction
from http.client import HTTPException
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request

import forecast as f
import workspace_api as api

START = date(2025, 4, 1)
DEMO = f.EXAMPLES
PLAN = f.load_plan(DEMO / "plan.json")
CUTOFF = date(2025, 4, 15)


def run_cli(*args):
    return subprocess.run([sys.executable, str(DEMO.parent / "forecast.py"), *args],
                          capture_output=True, text=True, check=False)


class ForecastTests(unittest.TestCase):
    def test_demo_warns_before_incurring_cost(self):
        values = f.validate_days(f.csv_days(DEMO / "daily-credits.csv"), START, CUTOFF)
        self.assertEqual(sum(values), 5600)
        cycle, recent = f.scenarios(PLAN, values, CUTOFF)
        self.assertEqual(cycle.end_total, 12000)
        self.assertIsNone(cycle.first_over)
        self.assertEqual(recent.end_total, 13920)
        self.assertEqual(recent.over_cost, Fraction("115.20"))
        self.assertEqual(recent.first_over, date(2025, 4, 27))

    def test_unknown_is_not_zero(self):
        for bad in ["", None, "-1", "NaN", "Infinity"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                f.validate_days([(START, bad)], START, START + f.DAY)
        self.assertEqual(f.validate_days([(START, "0")], START, START + f.DAY), [0])

    def test_outside_rows_and_input_order(self):
        rows = [(CUTOFF, ""), (START + f.DAY, "0.05"), (START - f.DAY, "55"), (START, "0.1")]
        self.assertEqual(f.validate_days(rows, START, START + 2 * f.DAY),
                         [Fraction("0.1"), Fraction("0.05")])

    def test_late_missing_and_duplicate_dates(self):
        for rows in [[(START, "3")], [(START, "3"), (START, "3")]]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                f.validate_days(rows, START, START + 2 * f.DAY)

    def test_realized_overage_and_closed_cycle(self):
        values = [Fraction(500)] * 30
        report, status = f.forecast(PLAN, values, PLAN.end + f.DAY, "Test")
        self.assertEqual(status, "OVER ALLOWANCE")
        self.assertIn("| Estimated overage to date (USD) | 180.00 |", report)
        self.assertEqual(f.scenarios(PLAN, values, PLAN.end + f.DAY)[0].over_cost, 180)
        self.assertIn("Cycle complete", report)

    def test_daily_budget_rounds_down_near_allowance(self):
        plan = f.Plan(START, START + 5 * f.DAY, Fraction(100), Fraction("0.1"), 2)
        cutoff = START + 3 * f.DAY
        values = [Fraction("33.32"), Fraction("33.32"), Fraction("33.31")]

        markdown, _ = f.forecast(plan, values, cutoff, "Test")
        self.assertIn("| Daily average that fits remaining credits | 0.01 |", markdown)
        report_json, _ = f.forecast_json(plan, values, cutoff, "Test")
        report = json.loads(report_json, parse_float=Decimal)
        self.assertEqual(report["schema_version"], 1)
        days = report["cycle"]["days_remaining"]
        budget = report["current_position"]["daily_budget_credits"]
        headroom = report["current_position"]["credits_remaining"]
        self.assertEqual(days, 3)
        self.assertEqual(budget, Decimal("0.01"))
        self.assertEqual(headroom, Decimal("0.05"))
        self.assertLessEqual(budget * days, headroom)
        self.assertGreater((budget + Decimal("0.01")) * days, headroom)

    def test_first_day_strictly_above_and_equality(self):
        p = f.Plan(START, START + 5 * f.DAY, Fraction(30), Fraction("0.1"), 2)
        first = f.scenarios(p, [Fraction(10)], START + f.DAY)[0]
        self.assertEqual(first.first_over, START + 3 * f.DAY)
        self.assertEqual(f.forecast(p, [Fraction(30)], START + f.DAY, "Test")[1], "AT ALLOWANCE")
        self.assertEqual(f.forecast(p, [Fraction(0)], START + f.DAY, "Test")[1], "WITHIN ALLOWANCE")

    def test_cli_signal_and_rendered_demo(self):
        demo = run_cli("--demo")
        check = run_cli("--demo", "--check")
        self.assertEqual(demo.returncode, 0)
        self.assertEqual(check.returncode, 3)
        self.assertEqual(demo.stdout, check.stdout)
        self.assertEqual(demo.stdout, (DEMO / "forecast.md").read_text(encoding="utf-8"))

    def test_short_history_is_labeled(self):
        case = f.scenarios(PLAN, [Fraction(15), Fraction(16)], START + 2 * f.DAY)[1]
        self.assertEqual(case.name, "Last 2 days")

    def test_inputs_fail_without_releasing_a_partial_report(self):
        result = run_cli("--csv", str(DEMO / "daily-credits.csv"), "--plan", str(DEMO / "plan.json"),
                         "--as-of", "2025-04-17", "--check")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("Missing credits", result.stderr)

    def test_expired_plan_and_first_day(self):
        for cutoff in ["2025-04-01", "2025-05-02"]:
            result = run_cli("--csv", str(DEMO / "daily-credits.csv"), "--plan", str(DEMO / "plan.json"),
                             "--as-of", cutoff)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")

    def test_csv_and_plan_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "input"
            p.write_text("date,credits,duplicate\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                list(f.csv_days(p))
            raw = json.loads((DEMO / "plan.json").read_text())
            for change in [{"included_credits": 0}, {"recent_days": 2.5}, {"cycle_end": "2025-03-01"}]:
                p.write_text(json.dumps(raw | change))
                with self.assertRaises(ValueError):
                    f.load_plan(p)


class ApiTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"CHATGPT_WORKSPACE_ID": "mock-workspace", "CHATGPT_ADMIN_KEY": "test-only"})
        env.start()
        self.addCleanup(env.stop)
        self.stamp = api.midnight(START)

    def row(self, offset=0):
        stamp = self.stamp + offset * 86400
        return {"object": "workspace.usage.result", "user_id": None, "actor": None, "start_time": stamp,
                "end_time": stamp + 86400, "totals": {"credits": 12, "cost_usd": None},
                "clients": [{"credits": 7}]}

    def test_http_errors_include_actionable_guidance(self):
        cases = [
            (401, "Check the workspace Admin key."),
            (403, "Check workspace eligibility, key scope and workspace selection."),
            (429, "Rate limit reached."),
            (500, "Check availability and try again."),
            (302, "Check availability and try again."),
        ]

        class FailingOpener:
            def __init__(self, error):
                self.error = error

            def open(self, request, timeout):
                raise self.error

        for status, guidance in cases:
            with self.subTest(status=status):
                error = HTTPError("https://api.chatgpt.com/test", status, "test", None, None)
                with patch.object(api, "build_opener", return_value=FailingOpener(error)):
                    with self.assertRaisesRegex(ValueError, f"HTTP {status}") as caught:
                        api.get_page(Request("https://api.chatgpt.com/test"))
                self.assertIn(guidance, str(caught.exception))

    def test_rate_limit_reports_validated_numeric_retry_after_without_retrying(self):
        cases = [
            ("120", "Retry after 120s."),
            (" 0001 ", "Retry after 1s."),
            (None, "Retry after the server's suggested interval."),
            ("later", "Retry after the server's suggested interval."),
            ("Wed, 16 Dec 2026 00:00:00 GMT", "Retry after the server's suggested interval."),
            ("99999999999", "Retry after the server's suggested interval."),
        ]
        for header, guidance in cases:
            headers = Message()
            if header is not None:
                headers["Retry-After"] = header
            error = HTTPError("https://api.chatgpt.com/test", 429, "test", headers, None)
            with self.subTest(header=header), patch.object(api, "build_opener") as opener:
                opener.return_value.open.side_effect = error
                with self.assertRaisesRegex(ValueError, "Daily Usage API returned HTTP 429") as caught:
                    api.get_page(Request("https://api.chatgpt.com/test"))
                self.assertIn(guidance, str(caught.exception))
                opener.return_value.open.assert_called_once()

    def test_rate_limited_cli_keeps_exit_two_and_emits_no_report(self):
        headers = Message()
        headers["Retry-After"] = "120"
        error = HTTPError("https://api.chatgpt.com/test", 429, "test", headers, None)
        stdout, stderr = StringIO(), StringIO()
        with patch.object(api, "build_opener") as opener, redirect_stdout(stdout), redirect_stderr(stderr):
            opener.return_value.open.side_effect = error
            code = f.main(["--api", "--plan", str(DEMO / "plan.json"), "--as-of", CUTOFF.isoformat(), "--check"])
        self.assertEqual(code, 2)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("Retry after 120s.", stderr.getvalue())

    def test_transport_and_json_response_errors_are_normalized(self):
        class FailingOpener:
            def __init__(self, error):
                self.error = error

            def open(self, request, timeout):
                raise self.error

        for error in [URLError("offline"), TimeoutError("timed out"), HTTPException("protocol error")]:
            with self.subTest(error=type(error).__name__), patch.object(
                api, "build_opener", return_value=FailingOpener(error)
            ):
                with self.assertRaisesRegex(ValueError, "Could not read the complete API response"):
                    api.get_page(Request("https://api.chatgpt.com/test"))

        class ResponseOpener:
            def __init__(self, body):
                self.body = body

            def open(self, request, timeout):
                return BytesIO(self.body)

        with patch.object(api, "build_opener", return_value=ResponseOpener(b"{invalid")):
            with self.assertRaisesRegex(ValueError, "Daily Usage API returned invalid JSON"):
                api.get_page(Request("https://api.chatgpt.com/test"))

        with patch.object(api, "build_opener", return_value=ResponseOpener(b'{"usage": 1.25}')):
            result = api.get_page(Request("https://api.chatgpt.com/test"))
        self.assertEqual(result["usage"], Decimal("1.25"))

    def test_pages_use_workspace_totals_and_stable_query(self):
        calls = []

        def fake(request):
            query = parse_qs(urlsplit(request.full_url).query)
            calls.append(query)
            idx = len(calls) - 1
            return {"data": [self.row(idx)], "has_more": idx == 0, "next_page": "continue" if idx == 0 else None}

        result = list(api.workspace_days(START, START + 2 * f.DAY, fake))
        self.assertEqual(result, [(START, 12), (START + f.DAY, 12)])
        self.assertEqual(calls[0], {"group": ["workspace"], "start_time": [str(self.stamp)],
                                    "end_time": [str(self.stamp + 2 * 86400)]})
        self.assertEqual(calls[1], calls[0] | {"page": ["continue"]})

    def test_empty_intermediate_page_follows_cursor(self):
        pages = iter([
            {"data": [], "has_more": True, "next_page": "continue"},
            {"data": [self.row()], "has_more": False},
        ])
        queries = []

        def fake(request):
            queries.append(parse_qs(urlsplit(request.full_url).query))
            return next(pages)

        self.assertEqual(list(api.workspace_days(START, START + f.DAY, fake)), [(START, 12)])
        self.assertEqual(len(queries), 2)
        self.assertEqual(queries[1], queries[0] | {"page": ["continue"]})

    def test_reject_unexpected_page_envelopes_and_rows(self):
        bad_pages = [
            None,
            [],
            {},
            {"data": []},
            {"data": {}, "has_more": False},
            {"data": [], "has_more": "false"},
        ]
        for page in bad_pages:
            with self.subTest(page=page), self.assertRaisesRegex(ValueError, "Unexpected Daily Usage page format"):
                list(api.workspace_days(START, START + f.DAY, lambda request: page))

        malformed_rows = [
            None,
            {"start_time": self.stamp},
            self.row() | {"actor": {"id": "user"}},
            self.row() | {"totals": None},
            self.row() | {"totals": []},
        ]
        for row in malformed_rows:
            page = {"data": [row], "has_more": False}
            with self.subTest(row=row), self.assertRaises(ValueError):
                list(api.workspace_days(START, START + f.DAY, lambda request: page))

    def test_reject_unavailable_mixed_unit_or_per_user_rows(self):
        for change in [{"user_id": "mock"}, {"totals": {"credits": None}},
                       {"totals": {"credits": 12, "cost_usd": 1}}, {"start_time": self.stamp + 5}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                list(api.workspace_days(START, START + f.DAY,
                                        lambda req: {"data": [self.row() | change], "has_more": False}))

    def test_incomplete_pages(self):
        for token in [None, "", 0, [], "repeated"]:
            with self.subTest(token=token), self.assertRaises(ValueError):
                list(api.workspace_days(START, START + f.DAY,
                                        lambda req: {"data": [], "has_more": True, "next_page": token}))


if __name__ == "__main__":
    unittest.main()
