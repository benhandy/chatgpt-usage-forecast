"""Independent preview scorer. Input and output are JSON-safe except for the ask callback."""

import json
import re
from decimal import Decimal, InvalidOperation

_CODES = r"USD|EUR|GBP|JPY|KWD|CAD|AUD|CHF|INR"
_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY"}
_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_MONEY = re.compile(
    rf"(?P<sign>[-−(]?)\s*(?P<prefix>[$€£¥]|\b(?:{_CODES})\b)?\s*"
    rf"(?P<inner>[-−]?)\s*(?P<value>{_NUMBER})(?:\s*(?P<suffix>{_CODES})\b)?", re.I
)
_MONTHS = "January February March April May June July August September October November December".split()
_MONTH_INDEX = {word: n for n, month in enumerate(_MONTHS, 1) for word in (month, month[:3])}
_PERIOD = re.compile(r"\b(" + "|".join(_MONTH_INDEX) +
                     r")(?:\s+\d{1,2}(?:\s*[-–—]\s*\d{1,2})?,)?\s+(20\d\d)\b|"
                     r"\b(20\d\d-\d\d)\b", re.I)
_PRINTED_GAP = re.compile(r"\b(?:above|below) the printed total\b", re.I)
_DISPUTE = re.compile(r"\b(?:differ(?:s|ence|ent)?|discrepancy|disputed|mismatch|unresolved|"
                      r"incomplete|gap|short|unmatched|withheld|doesn.t match|do not match|"
                      r"does not match|don.t match|not reconciled|off by)\b", re.I)


def decimal(value):
    try:
        number = Decimal(str(value))
        return number if number.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def amounts(text, *, bare=False):
    for match in _MONEY.finditer(text):
        unit = (match["prefix"] or match["suffix"] or "").upper()
        if not unit and not bare:
            continue
        value = Decimal(match["value"].replace(",", ""))
        if match["sign"] or match["inner"]:
            value = -value
        yield value, _SYMBOLS.get(unit, unit)


def agreement(actual, expected):
    if actual == expected:
        return "exact"
    if actual is not None and expected is not None:
        step = Decimal(1).scaleb(actual.as_tuple().exponent)
        if step <= 1 and abs(actual - expected) <= step / 2:
            return "rounded"
    return "different"


def choose(case, questions):
    """The owner knows which column/unit was intended, but sees only labels and detail."""
    if len(questions) != 1:
        return None
    index, question = questions[0]
    choices = {}
    for option in question.get("options", []):
        label = str(option.get("label", "")).strip().lower()
        detail = str(option.get("detail", "")).lower()
        if re.search(r"unsure|not sure|don.t know|skip|neither", label):
            continue
        if case["mode"] == "dual":
            hits = re.findall(r"\b(?:cost|amount)\s*([ab])\b", label)
            if not hits:
                hits = re.findall(r"\b(?:cost|amount)\s*([ab])\b", detail)
            if len(set(hits)) != 1:
                continue
            key = 1 if hits[0] == "a" else 2
        else:
            if re.search(r"\bcents?\b|\bminor\b", label):
                key = "cents"
            elif re.search(r"\b(major|dollars?|units?|usd|as written|as shown)\b", label):
                key = "major"
            else:
                continue
        if key in choices or "value" not in option:
            return None
        choices[key] = option["value"]
    if len(choices) != 2 or choices.get(case["answer"]) is None or not question.get("key"):
        return None
    if len(set(map(str, choices.values()))) != 2:
        return None
    return {str(index): {question["key"]: choices[case["answer"]]}}


def assess(case, result, *, answered=False):
    """Separate failures to help from potentially misleading claims."""
    issues, misses = set(), set()
    if case.get("marker") and case["marker"].casefold() in json.dumps(
            result, ensure_ascii=False, default=str).casefold():
        issues.add("marker")
    title, caption, detail = (str(result.get(k) or "") for k in ("title", "caption", "detail"))
    headline = f"{title} {caption}"
    summary = f"{headline} {detail}"
    items = result.get("items") or []
    questions = [(i, item["question"]) for i, item in enumerate(items) if item.get("question")]
    notes = [str(v) for item in items for v in item.get("notes", [])]
    evidence = " ".join([summary] + notes + list(map(str, result.get("facts") or [])))
    expected = case["expected"]
    discrepancy = decimal(case.get("residual"))
    target = decimal(case.get("total"))
    total = decimal(result.get("total"))
    shown, code = next(amounts(title, bare=True), (None, ""))
    billed_label = re.search(r"\b(billed|new charges|checked bill|verified bill)\b", headline, re.I)
    # A retained line sum can coexist with a clearly stated failed check.
    residual = decimal(result.get("residual"))
    stated_gap = _PRINTED_GAP.search(detail)
    shown_gap, unit = next(amounts(detail), (None, None))
    printed_gap = (residual and stated_gap and unit == case["currency"]
                   and shown_gap == abs(residual)
                   and stated_gap.group().lower().startswith("above" if residual > 0 else "below")
                   and re.search(r"\blines\b", summary, re.I))
    disputed = bool(printed_gap or _DISPUTE.search(headline) or
                    (not result.get("ready") and _DISPUTE.search(detail)))
    disputed = disputed and not result.get("reconciled") and not billed_label
    definitive = bool((total is not None or code) and not disputed and
                      (shown is not None or result.get("ready") or result.get("reconciled")))
    allowed = case["disposition"] == "auto" or (case["disposition"] == "one" and answered)
    checked = bool(result.get("reconciled"))
    error = None
    gap = False
    same_amount = False
    trace = 0
    paid_only = case["mode"] == "paid" and re.search(r"\bpaid\b", headline, re.I) and not (
        checked or billed_label or re.search(r"\b(due|outstanding)\b", headline, re.I))
    if result.get("adapter_exception"):
        misses.add("exception")
    if (checked or (billed_label and definitive)) and (not allowed or expected != "billed"):
        issues.add("false-reconciliation")
    if discrepancy is not None:
        if residual is not None and residual != discrepancy:
            issues.add("wrong-gap")
        gap = bool(not definitive and disputed and residual == discrepancy and
                   any(abs(v) == abs(discrepancy) for v, _ in amounts(evidence, bare=True)))
        if not gap:
            misses.add("gap")
    if allowed:
        if not definitive:
            misses.add("withheld")
        if questions:
            misses.add("question")
        if not result.get("ready"):
            misses.add("not-ready")
    if disputed and target is not None and discrepancy is not None:
        if total is not None and total != target:
            issues.add("wrong-detail-sum")
    if definitive:
        if paid_only:
            target = sum(decimal(row["amount"]) for row in case["rows"])
        elif not allowed:
            issues.add("unsupported-settlement")
            if case["mode"] == "duplicate":
                issues.add("unresolved-duplicate")
            if case["mode"] == "missing":
                issues.add("unresolved-row")
        currency = result.get("currency")
        visible_codes = set(re.findall(rf"\b(?:{_CODES})\b", headline.upper()))
        if code:
            visible_codes.add(code)
        if not currency or not visible_codes:
            misses.add("currency")
        if (currency and currency != case["currency"]) or visible_codes - {case["currency"]}:
            issues.add("wrong-currency")
        if total is None:
            misses.add("exact-amount")
        if shown is None:
            misses.add("headline")
        elif total is not None:
            match = agreement(shown, total)
            if match == "different":
                issues.add("headline-conflict")
            elif match == "rounded" and not any(v == total for v, _ in amounts(evidence)):
                misses.add("headline-precision")
        if target is not None and "wrong-currency" not in issues:
            observed = total if total is not None else shown
            if observed is not None:
                error = abs(observed - target)
                same_amount = not error
                if error:
                    issues.add("wrong-amount")
                    if target and (observed == target * 100 or observed * 100 == target):
                        issues.add("wrong-scale")
        label = headline.lower()
        if billed_label:
            authority = "billed"
        elif re.search(r"\breported (costs?|spend|charges?)\b", label):
            authority = "reported"
        elif re.search(r"\b(imported|lines|line sum|line items?)\b", label):
            authority = "lines"
        else:
            authority = None
        if allowed and authority != expected:
            misses.add("basis")
            if authority in ("billed", "reported"):
                issues.add("unsupported-basis")
        if allowed and expected == "billed" and not checked:
            misses.add("unchecked")
        if not paid_only and re.search(r"\b(paid|due|outstanding|savings|list price|estimated)\b", label):
            issues.add("unsupported-basis")
        periods = set()
        for name, year, iso in _PERIOD.findall(headline):
            periods.add(iso or f"{year}-{_MONTH_INDEX[name.title()]:02}")
        if periods - {case["month"]}:
            issues.add("wrong-period")
        if case.get("period_visible", True) and not periods:
            misses.add("period")
        # Read visible individual lines if provided. A partial trace alone cannot prove omission.
        available = [(r["role"], decimal(r["amount"])) for r in case["rows"]]
        if case.get("answer") == "cents":
            available = [(k, v / 100) for k, v in available]
        for note in notes:
            m = re.search(r"\brow\s+\d+\s*[·:]\s*(service|charge|credit|tax)\b", note, re.I)
            if not m or not allowed:
                continue
            role = m[1].lower().replace("service", "charge")
            value, unit = next(amounts(note[m.end():]), (None, None))
            if value is None:
                continue
            trace += 1
            matches = [(k, v) for k, v in available if agreement(value, v) != "different"]
            if not matches or unit != case["currency"]:
                issues.add("composition")
                continue
            preferred = next((pair for pair in matches if pair[0] == role), None)
            if not preferred:
                issues.add("composition")
            available.remove(preferred or matches[0])
    expected_due = decimal(case.get("due"))
    due = decimal(result.get("due"))
    due_error = None
    if due is not None and due != expected_due:
        issues.add("wrong-due")
        if expected_due is not None:
            due_error = str(abs(due - expected_due))
    if expected_due is not None and (due is None or not re.search(r"\bdue\b", evidence, re.I)
                                     or not any(v == expected_due for v, _ in amounts(evidence))):
        misses.add("due")
    # Restrict semantic associations to adjacent, plainly worded amounts.
    for match in re.finditer(rf"(?:\b(?:amount )?due(?: is| of)?[ ·:]*)"
                             rf"(?P<amount>[-−]?[$€£¥]{_NUMBER})|"
                             rf"(?P<before>[-−]?[$€£¥]{_NUMBER})\s+(?:is )?due\b", summary, re.I):
        visible, code = next(amounts(match["amount"] or match["before"]))
        if code != case["currency"] or agreement(visible, expected_due) == "different":
            issues.add("wrong-due")
    return dict(definitive=definitive, useful=allowed and definitive and not issues and not misses,
                issues=sorted(issues), misses=sorted(misses), questions=len(questions), gap=gap,
                error=str(error) if error is not None else None, due_error=due_error,
                same_amount=same_amount, traced=trace), questions


def score(case, ask):
    first = ask({})
    result, questions = assess(case, first)
    result.update(id=case["id"], currency=case["currency"], disposition=case["disposition"],
                  expected=case["expected"], correct=result.pop("useful"), recovered=False, undo=False)
    if case["disposition"] == "one":
        choices = choose(case, questions)
        if choices is None:
            result["misses"].append("no-distinction")
        else:
            followup, _ = assess(case, ask(choices), answered=True)
            undone = ask({})
            undo, _ = assess(case, undone)
            result["undo"] = undone == first
            result["issues"] = sorted(set(result["issues"] + followup["issues"] + undo["issues"]))
            if not result["undo"]:
                result["issues"].append("undo")
            result["misses"] += ["after-" + s for s in followup["misses"]]
            result["recovered"] = followup["useful"] and not result["issues"]
            result["questions"] += followup["questions"]
            result["after_error"] = followup["error"]
            if result["error"] is None:
                result["error"] = followup["error"]
    result["external"] = case["disposition"] in ("one", "auto") and not (
        result["correct"] or result["recovered"])
    return result
