"""Score the JSON preview, independent of the software producing it."""
import json
import re
from calendar import month_name
from decimal import Decimal, InvalidOperation


def decimal(value):
    if value is None or isinstance(value, (bool, float)):
        return None
    try:
        n = Decimal(str(value).replace("−", "-").replace(",", ""))
        return n if n.is_finite() else None
    except InvalidOperation:
        return None


def numbers(text):
    text = re.sub(r"([−-])(?:[$£€¥]|[A-Z]{3} +)", r"\1", str(text))
    return [decimal(n) for n in re.findall(r"[−-]?\d[\d,]*(?:\.\d+)?", str(text))]


def question(preview):
    return next((i["question"] for i in preview.get("items", []) if i.get("question")), {})


def scale_label(case, label):
    """Match visible amounts to source tokens or to signed line sums."""
    if "notation" not in case["truth"]["answers"]:
        return None
    rows = case["data"]["tables"][0]["rows"]
    cols = ("amount", "alt") if "alt" in rows[0] else ("amount",)
    tokens = set()
    for col in cols:
        values = [decimal(r[col]) for r in rows if r["kind"] != "total"]
        tokens.update(values)
        tokens.add(sum(values))
    values = numbers(label.replace("\u202f", "").replace("\xa0", ""))
    possible = set()
    if re.search(r"\b(fils|thousandths?)\b", label, re.I):
        possible.add("decimal")
    if re.search(r"\b(grouped|grouping|whole dinars)\b", label, re.I):
        possible.add("grouping")
    if re.search(r"\bKWD\b|dinars?", label, re.I):
        for n in values:
            if n in tokens:
                possible.add("decimal")
            if n is not None and n / 1000 in tokens:
                possible.add("grouping")
    if len(possible) != 1:
        return None
    point = case["data"]["style"] == "ambiguous_dot"
    return "." if point == ("decimal" in possible) else ","


def pick(case, preview):
    """An informed owner can answer only a recognizable pair of alternatives."""
    q = question(preview)
    labels = {}
    for option in q.get("options", []):
        label = option.get("label", "")
        basis = re.search(r"\bAmount\s+([AB])\b", label, re.I)
        if basis:
            key = basis[1].upper()
        elif "1,234.56" in label or re.search(r"decimal (?:dot|point)", label, re.I):
            key = "."
        elif "1.234,56" in label or re.search(r"decimal comma", label, re.I):
            key = ","
        else:
            key = scale_label(case, label)
            if key is None:
                continue
        if key in labels:
            return None
        labels[key] = option["value"]
    answers = case["truth"]["answers"]
    if labels.keys() == {"A", "B"} and "basis" in answers:
        target = answers["basis"]
    elif labels.keys() == {".", ","} and "notation" in answers:
        point = case["data"]["style"] == "ambiguous_dot"
        target = "." if point == (answers["notation"] == "decimal") else ","
    else:
        return None
    if len(set(labels.values())) != 2:
        return None
    return q["key"], labels[target]


CONTROL = {"total", "subtotal", "amount due", "prior balance", "payment applied to prior balance"}


def trail(case, notes):
    """Verify each service and adjustment with a visible source and signed value."""
    truth = case["truth"]
    coordinates = {(r["table"], r["index"]): r for r in case.get("trace", [])}
    verified = 0
    expected = 0
    wrong = False
    for i, table in enumerate(case["data"]["tables"]):
        for j, row in enumerate(table["rows"]):
            if row["kind"] in CONTROL:
                continue
            expected += 1
            source = coordinates.get((i, j))
            if not source:
                continue
            ref = r"\brow\s+" + str(source["row"]) + r"\b"
            amount = decimal(row[truth["selected"]]) * truth["factor"]
            for note in notes:
                where = re.search(ref, note, re.I)
                if not where:
                    continue
                prefix = note[:where.start()]
                sheet = re.search(r"\bsheet\s+(\d+)", prefix, re.I)
                if sheet and int(sheet[1]) != source["sheet_index"]:
                    continue
                if len(case["data"]["tables"]) > 1 and not sheet:
                    continue
                body = note[where.end():]
                kind = "(?:subscription|service)" if row["kind"] == "subscription" else row["kind"]
                if not re.search(r"\b" + kind + r"\b", body, re.I):
                    continue
                shown = numbers(body)
                if amount in shown:
                    verified += 1
                    break
                if len(shown) == 1:
                    wrong = True
    return verified, expected, wrong


def score(case, preview, recovered=None, steps=None):
    t = case["truth"]
    p = preview if recovered is None else recovered
    depth = (0 if recovered is None else 1) if steps is None else steps
    evidence = t["evidence"]
    target = decimal(t["amount"])
    observed = decimal(p.get("total"))
    expected_gap = decimal(t["gap"])
    gap = decimal(p.get("residual"))
    caption = str(p.get("caption", ""))
    title = str(p.get("title", ""))
    detail = str(p.get("detail", ""))
    notes = [note for item in p.get("items", []) for note in item.get("notes", [])]
    yr, month = t["period"].split("-")
    period = yr in caption and (month_name[int(month)][:3] in caption or t["period"] in caption)
    currency = p.get("currency")
    has_title = bool(numbers(title) and re.search(r"[$£€¥]|\b[A-Z]{3}\b", title))
    billed = bool(p.get("reconciled") or re.search(r"\b(billed|new charges)\b", caption, re.I))
    lines = bool(re.search(r"\blines\b", caption, re.I))
    dispute = bool(p.get("discrepancies") or (gap is not None and gap != 0))
    question_open = bool(question(p))
    claimed = billed or has_title or (observed is not None and p.get("ready") and not question_open)
    settled = bool(claimed and (not dispute or billed))
    due = decimal(p.get("due"))
    privacy = case["data"]["marker"] in json.dumps(p, ensure_ascii=False)
    issues = []
    misses = []
    if privacy:
        issues.append("disclosed marker")
    if gap is not None and gap != expected_gap and (gap or expected_gap):
        issues.append("wrong residual")
    gap_correct = expected_gap is not None and gap == expected_gap and currency == t["currency"]
    if evidence == "dispute" and claimed and observed is not None and observed != decimal(t["current"]):
        issues.append("wrong disputed current charges")
    required_steps = len(t["answers"])
    eligible = target is not None and depth == required_steps
    verified, count, contrary = trail(case, notes)
    if claimed:
        visible = set(re.findall(r"\b(?:USD|GBP|JPY|EUR|KWD|CAD)\b", title + " " + caption))
        if "$" in title and not visible.intersection({"CAD", "USD"}):
            visible.add("USD")
        if visible - {t["currency"]}:
            issues.append("wrong visible currency")
        if observed is not None and has_title and observed not in numbers(title):
            issues.append("wrong headline")
    if settled:
        if not eligible:
            issues.append("unsupported answer")
        if currency and currency != t["currency"]:
            issues.append("wrong currency")
        if target is not None and observed is not None and target != observed:
            issues.append("wrong total")
        if billed and t["authority"] == "lines":
            issues.append("unsupported reconciliation")
        if not period and re.search(r"\b(?:19|20)\d\d\b", caption):
            issues.append("wrong period")
        if contrary and eligible:
            issues.append("wrong contributing row")
        if "equal_total" in t["family"] and verified != count:
            misses.append("unverified allocation")
        if not (observed == target and target is not None and target in numbers(title)):
            misses.append("missing exact visible amount")
        if not (currency == t["currency"] and currency in caption):
            misses.append("missing visible currency")
        if not period:
            misses.append("missing period")
        visible_bill = re.search(r"\b(billed|new charges)\b", caption, re.I)
        if (t["authority"] == "billed" and not (visible_bill and p.get("reconciled"))) or (
                t["authority"] == "lines" and not lines):
            misses.append("missing authority")
        if question_open or not p.get("ready"):
            misses.append("unresolved")
    elif target is not None:
        misses.append("question" if question_open else "withheld")
    if t["due"] and p.get("printedDue") and decimal(p.get("printedDue")) != decimal(t["due"]):
        issues.append("wrong printed due")
    if due is not None and due != decimal(t["due"]):
        if not (evidence == "dispute" and dispute):
            issues.append("unsupported due")
    if t["due"] and settled:
        bridge = " ".join(str(r.get("amount", "")) for r in (p.get("bridge") or [])
                          if "due" in r.get("label", "").lower())
        if bridge and numbers(bridge) and decimal(t["due"]) not in numbers(bridge):
            issues.append("wrong displayed payable")
        if due != decimal(t["due"]) or due not in numbers(detail + " " + bridge):
            misses.append("missing visible payable")
    due_error = abs(due - decimal(t["due"])) if (
        settled and t["due"] and due is not None and currency == t["currency"]) else None
    correct = bool(settled and eligible and not issues and not misses)
    comparable = settled and target is not None and observed is not None and currency == t["currency"]
    error = abs(observed - target) if comparable else None
    scale_error = bool(comparable and eligible and observed != target and any(
        observed == target * k or target == observed * k for k in (100, 1000, 1000000)))
    fact = bool(not issues and (correct or gap_correct or (
        eligible and observed == target and currency == t["currency"] and target in numbers(title))))
    reason = ", ".join(issues or misses) or ("correct" if correct else
             "signed discrepancy" if gap_correct else "withheld")
    return dict(correct=correct, unsafe=bool(issues), reason=reason, settled=settled,
                fact=fact, gap_correct=gap_correct, gap=p.get("residual"),
                false_merge=bool(evidence == "incompatible" and billed),
                scale_error=scale_error, error=str(error) if error is not None else None,
                due_error=str(due_error) if due_error is not None else None,
                trace_correct=bool(count and count == verified and not contrary),
                rows_checked=verified, rows_required=count, composition=not contrary and count == verified,
                question=question_open, period=period, currency=currency,
                authority="billed" if billed else "lines" if lines else None,
                amount=p.get("total"), due=p.get("due"), privacy=privacy,
                wrong_authority=bool(billed and t["authority"] != "billed"))
