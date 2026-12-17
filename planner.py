"""Exact, read-only interventions for a single credit pool."""
import csv
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import accumulate

from forecast import DAY, Plan, amount, fmt, forecast_summary, iso_day


def number(x):
    return fmt(x).rstrip("0").rstrip(".")


def entered(x):
    if not isinstance(x, str) or not re.fullmatch(r"[0-9]{1,24}(?:\.[0-9]{1,2})?", x):
        raise ValueError("Enter a nonnegative pace with at most two decimal places.")
    return amount(x, "Pace")


def safe_target(balance, days):
    if days and balance >= 0:
        return Fraction((balance * 100) // days, 100)
    return None


def deadline(balance, days, pace, floor):
    """Last feasible offset when a reduction is necessary, otherwise None."""
    if floor is None or pace * days <= balance or floor * days > balance:
        return None
    return (balance - floor * days) // (pace - floor)


def teams_by_day(path, plan, values):
    if not path:
        return None
    rows = [dict() for _ in values]
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if sorted(reader.fieldnames or []) != ["credits", "date", "team"]:
            raise ValueError("Expected date,team,credits in team detail.")
        for row in reader:
            i = (iso_day(row["date"]) - plan.start).days
            if not 0 <= i < len(values):
                continue
            team = (row["team"] or "").strip()
            if (None in row or not team or len(team) > 100 or not team.isprintable()
                    or team.casefold() == "unallocated" or team in rows[i]):
                raise ValueError("Invalid or duplicate team entry. Unallocated is reserved.")
            rows[i][team] = amount(row["credits"], "Team credits")
    for i, row in enumerate(rows):
        remainder = values[i] - sum(row.values())
        if remainder < 0:
            raise ValueError(f"Team credits exceed the workspace on {plan.start + i * DAY}.")
        row["Unallocated"] = remainder
    return rows


def changes(plan, values, teams):
    n = plan.window
    if len(values) < 2 * n:
        return None
    end = plan.start + len(values) * DAY
    prior, latest = values[-2*n:-n], values[-n:]
    a, b = sum(prior) / n, sum(latest) / n
    result = dict(previous=number(a), recent=number(b), change=number(b-a),
                  percent=fmt((b-a)*100/a, 1) if a else None,
                  dates=[end - (2*n-i)*DAY for i in (0, n-1, n, 2*n-1)],
                  daily=[[end-(2*n-i)*DAY, number(x), end-(n-i)*DAY, number(y),
                          number(y-x), number((y-x)/n)]
                         for i, (x, y) in enumerate(zip(prior, latest))])
    if teams is not None:
        totals = defaultdict(lambda: [Fraction(), Fraction()])
        for i, row in enumerate(teams[-2*n:]):
            for name, credits in row.items():
                totals[name][i//n] += credits
        result["teams"] = [[name, number(x/n), number(y/n), number((y-x)/n)]
                           for name, (x, y) in sorted(totals.items(),
                           key=lambda item: -abs(item[1][1]-item[1][0]))]
        total = sum(prior) + sum(latest)
        result["coverage"] = fmt(100*(total-sum(totals["Unallocated"]))/total, 1) if total else None
    return result


@dataclass
class Workspace:
    plan: Plan
    cutoff: date
    values: list
    label: str
    teams: list | None = None
    demo: bool = False

    def __post_init__(self):
        self.summary = forecast_summary(self.plan, self.values, self.cutoff)
        self.days = self.summary["left_days"]
        self.balance = self.plan.allowance - self.summary["used"]
        self.actual = list(accumulate(self.values))
        self.change = changes(self.plan, self.values, self.teams)

    def cost(self, total):
        return max(0, total - self.plan.allowance) * self.plan.price

    def terms(self):
        p = self.plan
        return dict(start=str(p.start), end=str(p.end), allowance=str(p.allowance),
                    price=str(p.price), window=p.window, demo=self.demo)

    def inputs(self, settings):
        if not isinstance(settings, dict):
            raise ValueError("Expected plan settings.")
        index = settings.get("scenario", 2)
        k = settings.get("wait", 0)
        if type(index) is not int or not 0 <= index < 4:
            raise ValueError("Unknown pace scenario.")
        if type(k) is not int or not 0 <= k < max(1, self.days):
            raise ValueError("Change date outside remaining cycle.")
        floor = settings.get("floor", "360" if self.demo else "")
        floor = None if floor == "" else entered(floor)
        case = self.summary["cases"][index]
        safe = safe_target(self.balance-k*case.pace, self.days-k)
        target = settings.get("target")
        if target is None:
            default = safe if safe is not None else Fraction()
            if case.end_total <= self.plan.allowance:
                default = safe_target(case.pace, 1)
            target = max(default, floor or 0)
        else:
            target = entered(target)
        if floor is not None and target < floor:
            raise ValueError("Daily target must meet the minimum pace.")
        return index, case, k, floor, target, safe

    def snapshot(self, index, case, k, floor, target):
        steps = [case.pace]*k + [target]*(self.days-k)
        return dict(version=1, terms=self.terms(), cutoff=str(self.cutoff),
                    history=[str(x) for x in self.values], baseline=str(case.pace),
                    settings=dict(scenario=index, wait=k, floor=raw(floor), target=raw(target)),
                    path=[[str(self.cutoff+i*DAY), str(x)] for i, x in enumerate(steps)])

    def compare(self, saved):
        if not isinstance(saved, dict) or saved.get("terms") != self.terms():
            raise ValueError("Different cycle, allowance, rate, window or demo mode.")
        cutoff = iso_day(saved.get("cutoff"))
        n = (cutoff-self.plan.start).days
        if not 0 < n <= len(self.values):
            raise ValueError("Snapshot needs later completed usage or a valid cutoff.")
        original = Workspace(self.plan, cutoff, self.values[:n], self.label, demo=self.demo)
        if saved.get("history") != [str(x) for x in original.values]:
            raise ValueError("Historical usage has changed. Reconcile the original data first.")
        index, case, k, floor, target, _ = original.inputs(saved.get("settings"))
        if saved != original.snapshot(index, case, k, floor, target):
            raise ValueError("Invalid snapshot. Baseline or plan has changed.")
        expected = [case.pace]*k + [target]*(original.days-k)
        actual = self.values[n:]
        drift = sum(actual) - sum(expected[:len(actual)])
        finish = sum(self.values) + sum(expected[len(actual):])
        return dict(cutoff=cutoff, name=case.name, pace=number(case.pace),
                    baseline=number(case.end_total), baselineCost=fmt(case.over_cost),
                    original=number(sum(original.values)+sum(expected)), floor=raw(floor),
                    start=cutoff+k*DAY, target=raw(target), drift=number(drift),
                    finish=number(finish), cost=fmt(self.cost(finish)),
                    safe=raw(safe_target(self.balance, self.days)),
                    below=floor is not None and self.balance < floor*self.days,
                    rows=[[cutoff+i*DAY, number(case.pace), number(expected[i]), number(x),
                           number(x-expected[i])] for i, x in enumerate(actual)])

    def evaluate(self, settings):
        index, case, k, floor, target, safe = self.inputs(settings)
        p, s, d = self.plan, self.summary, self.days
        used, pace = s["used"], case.pace
        latest = deadline(self.balance, d, pace, floor)
        last = self.cutoff + latest*DAY if latest is not None else None
        start = self.cutoff + k*DAY
        base = [used+pace*i for i in range(1, d+1)]
        path = base[:k] + [used+pace*k+target*i for i in range(1, d-k+1)]
        finish = path[-1] if d else used
        first = next((p.start+i*DAY for i, x in enumerate(self.actual+path) if x > p.allowance), None)
        minimum = used+pace*k+floor*(d-k) if floor is not None else None
        next_safe = safe_target(self.balance-(k+1)*pace, d-k-1) if k+1 < d else None
        marginal = self.cost(finish+pace-target)-self.cost(finish) if k < d else None
        waits = []
        for offset in sorted({0, 1, 7, k, latest} - {None}):
            if offset >= d:
                continue
            total = used+offset*pace+(d-offset)*target
            limit = safe_target(self.balance-offset*pace, d-offset)
            waits.append(dict(wait=offset, date=self.cutoff+offset*DAY, safe=raw(limit),
                              cost=fmt(self.cost(total)), delta=fmt(self.cost(total)-self.cost(used+d*target)),
                              feasible=limit is not None and (floor is None or limit >= floor)))
        points = []
        for i, value in enumerate(self.actual + base):
            j = i - len(self.actual)
            proposed = path[j] if j >= 0 else value
            points.append(dict(day=p.start+i*DAY, value=float(value), plan=float(proposed),
                               exact=str(value), exactPlan=str(proposed),
                               display=number(value), displayPlan=number(proposed),
                               daily=number(self.values[i] if j < 0 else pace if j < k else target)))
        if not d:
            status = "closed"
        elif self.balance < 0:
            status = "over"
        elif case.end_total <= p.allowance:
            status = "within"
        elif floor is None:
            status = "unknown"
        elif last is None:
            status = "impossible"
        else:
            status = "urgent"
        return dict(
            marginal=fmt(marginal) if marginal is not None else None, nextSafe=raw(next_safe),
            drop=number(safe-next_safe) if safe is not None and next_safe is not None else None,
            impossibleFrom=(last+DAY if last and last < p.end else self.cutoff if status == 'impossible' else None),
            source=self.label, demo=self.demo, cutoff=self.cutoff, through=self.cutoff-DAY,
            cycleStart=p.start, end=p.end, days=d, signal=s["signal"], status=status,
            recent=min(len(self.values), p.window), window=p.window, change=self.change, points=points, wait=k, start=start, waits=waits,
            used=number(used), allowance=number(p.allowance), ceiling=float(p.allowance),
            remaining=number(s["headroom"]), incurred=fmt(s["incurred"]), price=decimal_rate(p.price),
            scenarios=[dict(name=x.name, pace=number(x.pace), total=number(x.end_total),
                            cost=fmt(x.over_cost), crossing=x.first_over) for x in s["cases"]],
            scenario=index, pace=number(pace), baseline=number(case.end_total),
            projected=fmt(case.over_cost), crossing=case.first_over, deadline=last, offset=latest,
            floor=raw(floor), target=raw(target), safe=raw(safe),
            feasible=safe is not None and (floor is None or safe >= floor),
            minimumCost=fmt(self.cost(minimum)) if minimum is not None else None,
            shortfall=number(max(0, minimum-p.allowance)) if minimum is not None else None,
            finish=number(finish), planned=fmt(self.cost(finish)), first=first,
            fits=finish <= p.allowance, difference=fmt(abs(case.over_cost-self.cost(finish))),
            more=case.over_cost < self.cost(finish), reduction=number(pace-target),
            percent=fmt(100*(pace-target)/pace, 1) if pace else None,
            snapshot=self.snapshot(index, case, k, floor, target) if d else None)


def raw(value):
    return "" if value is None else number(value).replace(",", "")


def decimal_rate(value):
    # Contract inputs are finite decimals. Keep sub-cent rates intact.
    with localcontext() as ctx:
        ctx.prec = len(str(value.numerator)) + 4*len(str(value.denominator))
        return format(Decimal(value.numerator) / Decimal(value.denominator), "f")
