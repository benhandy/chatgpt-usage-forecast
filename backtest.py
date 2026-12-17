"""Replay pace forecasts against a complete historical credit cycle."""
import argparse
import csv
import sys
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

from forecast import DAY, csv_days, fmt, forecast_scenarios, load_plan, validate_days


def score_cycle(plan, values):
    """Compare forecast origins with the completed cycle's actual total."""
    cycle_days = (plan.end - plan.start).days + 1
    if cycle_days <= plan.window:
        raise ValueError("The cycle must be longer than recent_days to produce forecast origins.")

    if len(values) != cycle_days:
        raise ValueError("Backtest requires one value per day.")
    actual_total = sum(values)
    actual_over = actual_total > plan.allowance
    actual_first_over = None
    running_total = Fraction(0)
    for offset, credits in enumerate(values):
        running_total += credits
        if actual_first_over is None and running_total > plan.allowance:
            actual_first_over = plan.start + offset * DAY

    origin_count = cycle_days - plan.window
    warning_origin_count = 0
    results = {}
    for completed_days in range(plan.window, cycle_days):
        cutoff = plan.start + completed_days * DAY
        cases = forecast_scenarios(plan, values[:completed_days], cutoff)
        # The cutoff day's usage is still unknown at the forecast origin.
        warning_eligible = actual_first_over is None or cutoff <= actual_first_over
        if warning_eligible:
            warning_origin_count += 1
        for case in cases:
            result = results.setdefault(case.name, {
                "errors": [], "warnings": 0, "false_warnings": 0,
                "missed_overages": 0, "first_warning": None,
            })
            result["errors"].append(abs(case.end_total - actual_total))
            if not warning_eligible:
                continue
            predicts_over = case.end_total > plan.allowance
            if predicts_over:
                result["warnings"] += 1
                if result["first_warning"] is None:
                    result["first_warning"] = cutoff
                if not actual_over:
                    result["false_warnings"] += 1
            elif actual_over:
                result["missed_overages"] += 1

    actual_overage = max(Fraction(0), actual_total - plan.allowance) * plan.price
    return (actual_total, actual_overage, actual_first_over,
            origin_count, warning_origin_count, results)


def backtest_report(plan, rows):
    values = validate_days(rows, plan.start, plan.end + DAY)
    (actual_total, actual_overage, actual_first_over,
     origin_count, warning_origin_count, results) = score_cycle(plan, values)
    lines = [
        "# Forecast backtest", "",
        "**Fictional backtest** · Each forecast uses only the daily credits available at that replay date.", "",
        f"Cycle {plan.start} through {plan.end} · {len(values)} completed daily totals",
        f"Actual cycle-end credits: {fmt(actual_total)} of {fmt(plan.allowance)} · Actual overage: ${fmt(actual_overage)}",
        f"Actual first day above allowance: {actual_first_over or 'None'}", "",
        f"{origin_count} replay origins · {warning_origin_count} eligible for warning scoring · first forecast after {plan.window} completed days",
        "",
        "| Pace method | Mean absolute error (credits) | Overage warnings | False warnings | Missed overage origins | First warning |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for name in results:
        result = results[name]
        mean_error = sum(result["errors"], Fraction(0)) / origin_count
        first_warning = result["first_warning"] or "None"
        warnings = f"{result['warnings']}/{warning_origin_count}" if warning_origin_count else "N/A"
        lines.append(
            f"| {name} | {fmt(mean_error)} | {warnings} | "
            f"{result['false_warnings']} | {result['missed_overages']} | {first_warning} |"
        )
    lines.extend([
        "",
        "Mean absolute error uses every replay. Warning metrics use only replays where completed usage was still at or below the allowance. A replay on the actual crossing day remains eligible because that day's usage is still unknown.",
        "",
        "A false warning is an eligible replay that projected an overage when the cycle ended within the allowance. A missed overage origin is an eligible replay that did not warn when the cycle ended above the allowance.",
        "",
        "Replays from one cycle are related observations, not independent evidence of forecast accuracy. This fictional example demonstrates the method; evaluate multiple completed cycles before drawing conclusions about a real workspace.",
    ])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True, help="complete daily totals for one finished cycle")
    parser.add_argument("--plan", type=Path, required=True, help="JSON file with cycle and contract inputs")
    args = parser.parse_args(argv)
    try:
        plan = load_plan(args.plan)
        if plan.end >= datetime.now(timezone.utc).date():
            raise ValueError("Backtesting requires a completed billing cycle.")
        report = backtest_report(plan, csv_days(args.csv))
    except (ValueError, KeyError, OSError, csv.Error, OverflowError) as err:
        print(f"Backtest unavailable: {err}", file=sys.stderr)
        return 2
    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
