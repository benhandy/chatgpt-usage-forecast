"""Forecast credit-pool exhaustion from complete UTC days. Python 3.10+."""
import argparse
import csv
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

from workspace_api import retry_page, workspace_days

DAY = timedelta(days=1)
EXAMPLES = Path(__file__).resolve().parent / "examples"


def amount(value, label):
    try:
        number = Decimal(str(value))
    except (ValueError, InvalidOperation) as err:
        raise ValueError(f"{label} must be a nonnegative decimal number.") from err
    if not number.is_finite() or number < 0:
        raise ValueError(f"{label} must be a finite, nonnegative number.")
    return Fraction(number)


def iso_day(value):
    if not isinstance(value, str):
        raise ValueError("Dates must use YYYY-MM-DD.")
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError("Dates must use YYYY-MM-DD.")
    return result


@dataclass(frozen=True)
class Plan:
    start: date
    end: date
    allowance: Fraction
    price: Fraction
    window: int


def load_plan(path):
    with path.open(encoding="utf-8-sig") as stream:
        raw = json.load(stream, parse_float=Decimal)
    if not isinstance(raw, dict):
        raise ValueError("Expected a JSON object in the plan file.")
    start, end = iso_day(raw["cycle_start"]), iso_day(raw["cycle_end"])
    allowance = amount(raw["included_credits"], "included_credits")
    price = amount(raw["overage_price_usd_per_credit"], "overage_price_usd_per_credit")
    window = raw.get("recent_days", 7)
    if end < start or allowance <= 0 or type(window) is not int or window < 1:
        raise ValueError("Check the cycle dates, positive allowance and positive integer recent_days.")
    return Plan(start, end, allowance, price, window)


def csv_days(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if sorted(reader.fieldnames or []) != ["credits", "date"]:
            raise ValueError("The CSV must contain exactly two columns: date,credits.")
        for row in reader:
            if None in row:
                raise ValueError(f"Extra CSV fields on line {reader.line_num}.")
            yield iso_day(row["date"]), row["credits"]


def validate_days(rows, start, cutoff):
    totals = {}
    for day, credits in rows:
        if start <= day < cutoff:
            if day in totals:
                raise ValueError(f"Duplicate date: {day}. Supply one workspace total per day.")
            totals[day] = amount(credits, f"Credits for {day}")
    values = []
    day = start
    while day < cutoff:
        if day not in totals:
            raise ValueError(f"Missing credits for {day}. Refresh the source or verify a genuine zero.")
        values.append(totals[day])
        day += DAY
    return values


@dataclass(frozen=True)
class Scenario:
    name: str
    pace: Fraction
    end_total: Fraction
    over_cost: Fraction
    first_over: date | None


def pace_scenario(plan, used, pace, cutoff, label):
    left_days = (plan.end - cutoff).days + 1
    total = used + pace * left_days
    excess = max(0, total - plan.allowance)
    first_over = None
    if used <= plan.allowance and total > plan.allowance:
        # The cutoff is the first projected day. Equality uses the last credit.
        first_over = cutoff + int((plan.allowance - used) // pace) * DAY
    return Scenario(label, pace, total, excess * plan.price, first_over)


def scenarios(plan, values, cutoff):
    """Return the cycle average and recent-window mean pace forecasts."""
    used = sum(values)
    recent = values[-plan.window:]
    return [
        pace_scenario(plan, used, used / len(values), cutoff, "Cycle to date"),
        pace_scenario(plan, used, sum(recent) / len(recent), cutoff, f"Last {len(recent)} days"),
    ]


def percentile(values, quantile):
    """Return a linearly interpolated percentile using exact fractions."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower_index = position.numerator // position.denominator
    upper_index = min(lower_index + 1, len(ordered) - 1)
    weight = position - lower_index
    return ordered[lower_index] * (1 - weight) + ordered[upper_index] * weight


def forecast_scenarios(plan, values, cutoff):
    """Return a cycle average plus lower, typical and higher recent paces."""
    used = sum(values)
    recent = values[-plan.window:]
    count = len(recent)
    return [
        pace_scenario(plan, used, used / len(values), cutoff, "Cycle to date"),
        pace_scenario(
            plan, used, percentile(recent, Fraction(1, 4)), cutoff,
            f"Lower recent pace (P25 of {count} days)",
        ),
        pace_scenario(
            plan, used, sum(recent) / count, cutoff,
            f"Typical recent pace (mean of {count} days)",
        ),
        pace_scenario(
            plan, used, percentile(recent, Fraction(3, 4)), cutoff,
            f"Higher recent pace (P75 of {count} days)",
        ),
    ]


def fmt(value, places=2):
    ratio = Fraction(value)
    number = Decimal(ratio.numerator) / Decimal(ratio.denominator)
    return f"{number:,.{places}f}"


def forecast_summary(plan, values, cutoff):
    used = sum(values)
    headroom = max(0, plan.allowance - used)
    incurred = max(0, used - plan.allowance) * plan.price
    left_days = (plan.end - cutoff).days + 1
    cases = forecast_scenarios(plan, values, cutoff)
    if used > plan.allowance:
        signal = "OVER ALLOWANCE"
    elif used == plan.allowance:
        signal = "AT ALLOWANCE"
    elif any(case.end_total > plan.allowance for case in cases):
        signal = "PROJECTED OVERAGE"
    else:
        signal = "WITHIN ALLOWANCE"
    # Round a usable daily budget down so following it cannot exceed the pool.
    if left_days:
        daily_cents = (headroom * 100) // left_days
        daily_budget = Fraction(daily_cents, 100)
    else:
        daily_budget = None
    return {
        "used": used,
        "headroom": headroom,
        "incurred": incurred,
        "left_days": left_days,
        "cases": cases,
        "signal": signal,
        "daily_budget": daily_budget,
    }


def json_number(value, places=2):
    """Serialize a report value as a JSON number at display precision."""
    return float(fmt(value, places).replace(",", ""))


def forecast_json(plan, values, cutoff, source):
    summary = forecast_summary(plan, values, cutoff)
    daily_budget = summary["daily_budget"]
    report = {
        "schema_version": 1,
        "signal": summary["signal"],
        "source": source,
        "cycle": {
            "start_date": plan.start.isoformat(),
            "end_date": plan.end.isoformat(),
            "data_through": (cutoff - DAY).isoformat(),
            "completed_days": len(values),
            "days_remaining": summary["left_days"],
        },
        "current_position": {
            "used_credits": json_number(summary["used"]),
            "included_credits": json_number(plan.allowance),
            "used_percent": json_number(100 * summary["used"] / plan.allowance, 1),
            "credits_remaining": json_number(summary["headroom"]),
            "estimated_overage_to_date_usd": json_number(summary["incurred"]),
            "daily_budget_credits": json_number(daily_budget) if daily_budget is not None else None,
        },
        "scenarios": [
            {
                "name": case.name,
                "credits_per_day": json_number(case.pace),
                "projected_cycle_end_credits": json_number(case.end_total),
                "estimated_total_overage_usd": json_number(case.over_cost),
                "first_projected_overage_date": case.first_over.isoformat() if case.first_over else None,
            }
            for case in summary["cases"]
        ],
        "assumptions": {
            "recent_days": plan.window,
            "typical_recent_pace": "mean",
            "lower_recent_pace_percentile": 25,
            "higher_recent_pace_percentile": 75,
            "scenario_probabilities_included": False,
            "overage_estimates_exclude_taxes": True,
        },
    }
    return json.dumps(report, indent=2, allow_nan=False), summary["signal"]


def forecast(plan, values, cutoff, source):
    summary = forecast_summary(plan, values, cutoff)
    used = summary["used"]
    headroom = summary["headroom"]
    incurred = summary["incurred"]
    left_days = summary["left_days"]
    cases = summary["cases"]
    signal = summary["signal"]
    safe_pace = fmt(summary["daily_budget"]) if summary["daily_budget"] is not None else "Cycle complete"
    lines = [
        "# ChatGPT usage forecast", "",
        f"**{signal}** · {source}", "",
        f"Cycle {plan.start} through {plan.end} · Data through {cutoff - DAY} UTC",
        f"\n{len(values)} completed days · {left_days} days remaining",
        "", "| Current position | Value |", "| --- | ---: |",
        f"| Used credits | {fmt(used)} of {fmt(plan.allowance)} ({fmt(100 * used / plan.allowance, 1)}%) |",
        f"| Credits remaining | {fmt(headroom)} |",
        f"| Estimated overage to date (USD) | {fmt(incurred)} |",
        f"| Daily average that fits remaining credits | {safe_pace} |", "",
        "| Pace scenario | Credits/day | Cycle-end credits | Est. total overage (USD) | First day above allowance |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for case in cases:
        crossing = "Already above" if used > plan.allowance else (case.first_over or "None this cycle")
        lines.append(f"| {case.name} | {fmt(case.pace)} | {fmt(case.end_total)} | {fmt(case.over_cost)} | {crossing} |")
    if signal == "PROJECTED OVERAGE":
        lines.extend(["", f"Compare the recent pace with the remaining daily budget of {safe_pace} credits."])
    lines.extend([
        "",
        "Cycle to date uses the full completed history. Typical recent pace is the mean of the recent window; lower and higher use the interpolated 25th and 75th percentiles of daily credits in that window.",
        "Each pace extends through cycle end. These are scenarios, not probabilities or confidence intervals. Estimates include any overage to date and exclude taxes.",
    ])
    return "\n".join(lines), signal


def add_source_arguments(parser):
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="run the reproducible fictional example")
    source.add_argument("--csv", type=Path, help="normalized CSV with date and credits")
    source.add_argument("--api", action="store_true", help="read workspace-level Daily Usage from ChatGPT")
    parser.add_argument("--plan", type=Path, help="JSON file with cycle and contract inputs")
    parser.add_argument("--as-of", type=iso_day, help="first excluded UTC day (default: today UTC)")


def read_usage(args):
    """Normalize one credit-only workspace to completed UTC days."""
    plan = load_plan(EXAMPLES / "plan.json" if args.demo else args.plan)
    today = datetime.now(timezone.utc).date()
    cutoff = date(2025, 4, 15) if args.demo else (args.as_of or today)
    if cutoff > today:
        raise ValueError("The as-of date cannot include days that have not finished.")
    if not plan.start < cutoff <= plan.end + DAY:
        raise ValueError("Use a plan covering the completed days. To replay a closed cycle, set --as-of to the day after cycle end.")
    if args.api:
        rows = (workspace_days(plan.start, cutoff, retry_page) if getattr(args, "retry", False)
                else workspace_days(plan.start, cutoff))
        label = "Workspace daily usage API"
    else:
        rows = csv_days(EXAMPLES / "daily-credits.csv" if args.demo else args.csv)
        label = "Fictional demo" if args.demo else "Workspace daily totals CSV"
    values = validate_days(rows, plan.start, cutoff)
    return plan, cutoff, values, label


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    add_source_arguments(parser)
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown",
                        help="report format (default: markdown)")
    parser.add_argument("--check", action="store_true", help="exit 3 for a risk or an exhausted allowance")
    args = parser.parse_args(argv)
    if args.demo and (args.plan or args.as_of):
        parser.error("--demo has a fixed plan and as-of date.")
    if not args.demo and not args.plan:
        parser.error("--plan is required with --csv or --api.")
    try:
        plan, cutoff, values, label = read_usage(args)
        if args.format == "json":
            report, signal = forecast_json(plan, values, cutoff, label)
        else:
            report, signal = forecast(plan, values, cutoff, label)
    except (ValueError, KeyError, OSError, csv.Error, OverflowError) as err:
        print(f"Forecast unavailable: {err}", file=sys.stderr)
        return 2
    print(report)
    return 3 if args.check and signal != "WITHIN ALLOWANCE" else 0


if __name__ == "__main__":
    sys.exit(main())
