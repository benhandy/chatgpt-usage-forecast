"""Independent semantic ledger, before serialization. No importer dependencies."""
from hashlib import sha256


def digest(seed, design, index, field):
    """Namespace draws so adding a field never changes other draws."""
    return sha256(f"rc/{seed}/{design}/{index}/{field}".encode()).hexdigest()


def cases(seed):
    for design in range(24):
        for index in range(25):
            yield make_case(seed, design, index)


def make_case(seed, design, index):
    def draw(field, low, high):
        return low + int(digest(seed, design, index, field), 16) % (high - low + 1)

    cid = digest(seed, design, index, "case")[:20]
    family = (
        "service", "subscriptions", "signed_credit", "tax", "subtotal",
        "carry_forward", "dated_service", "parallel_lines", "unit_cents",
        "control_scale", "zero_and_adjustment", "split_service", "exact_precision",
        "basis_choice", "basis_equal_total", "scale_choice", "scale_shared_total",
        "basis_and_scale", "basis_and_scale_equal_total", "charge_gap", "payable_gap",
        "identity_conflict", "overlap", "unsafe_source", "compensating_errors",
    )[index]
    evidence = (["auto"] * 13 + ["one"] * 4 + ["two"] * 2 +
                ["dispute", "dispute", "incompatible", "unanswerable", "unsafe",
                 "dispute"])[index]
    multi = design >= 14
    numeric = design in range(4, 11) or multi
    month = draw("month", 1, 12)
    period = f'{draw("year", 2023, 2026)}-{month:02}'
    currency = ("USD", "EUR", "GBP", "JPY", "USD", "CAD")[draw("ccy", 0, 5)]
    style = "plain"
    if index == 8:
        style, currency = "minor", "USD"
    if index == 9 and numeric:
        style, currency = "typed_control", "KWD"
    if index == 12:
        if numeric:
            style, currency = "typed", "KWD"
        else:
            currency = "USD"
    if 15 <= index <= 18:
        style = ("ambiguous_dot", "ambiguous_comma")[draw("point", 0, 1)]
        currency = "KWD"
    if index == 23:
        style = "unsafe"
    precision = {"KWD": 3, "JPY": 0}.get(currency, 2)
    if index == 12 and currency == "USD":
        precision = 5
    unit = 10 ** precision

    def money(n):
        if n is None:
            return None
        if unit == 1:
            return str(n)
        return ("-" if n < 0 else "") + f"{abs(n)//unit}.{abs(n)%unit:0{precision}d}"

    invoice = f'00{draw("invoice", 10000000, 99999999)}'
    ident = dict(invoice=invoice, account="EV-" + cid[:9], currency=currency)
    service_date = index in (6, 11)
    detail = []
    check = []
    projects = ["Harbor-" + cid[4:7], "Juniper-" + cid[7:10]]
    count = draw("line_count", 3, 5)
    charges = [draw(f"value-{k}", 8 * unit, 172 * unit - 1) for k in range(count)]
    if index == 7:
        charges[1] = charges[0]
    if index == 10:
        charges[-1] = 0
    answers = {}
    if index in (13, 14, 17, 18):
        answers["basis"] = "AB"[draw("basis", 0, 1)]
    if index in (15, 16, 17, 18):
        answers["notation"] = ("decimal", "grouping")[draw("notation", 0, 1)]
    factor = 1000 if answers.get("notation") == "grouping" else 1
    chosen = "alt" if answers.get("basis") == "B" else "amount"
    other = [v + draw(f"extra-{k}", 1, 10 * unit) for k, v in enumerate(charges)]
    if index in (14, 18):
        # Same sum, different project allocation.
        other = charges[:]
        other[0] -= unit
        other[1] += unit

    def row(kind, value, project="", alt=None, *, control=False):
        serial = len(detail) + len(check) + 1
        data = dict(ident, kind=kind, amount=money(value))
        if not (multi and control):
            data.update(line=f"00{serial:03}", project=project)
        if alt is not None:
            data["alt"] = money(alt)
        if service_date and not (multi and control):
            data["date"] = f"{period}-{draw('date-'+str(serial), 1, 27):02}"
        elif not (service_date and multi):
            data["period"] = period
        (check if control else detail).append(data)
        return data

    for k, v in enumerate(charges):
        project = projects[int(k >= 2)] if index == 7 else projects[k % 2]
        row("subscription" if index == 1 else "service", v, project,
            other[k] if "basis" in answers else None)
    if index == 22:
        detail[1] = detail[0].copy()
        charges[1] = charges[0]
    total = sum(charges if chosen == "amount" else other)
    if index in (4, 24):
        row("subtotal", total + int(index == 24))
    adjustments = []
    if index in (2, 4, 5, 11, 20, 24):
        adjustments.append(("credit", -draw("credit", unit, 6 * unit)))
    if index in (3, 4, 5, 11, 20):
        adjustments.append(("tax", draw("tax", unit, 9 * unit)))
    if index == 10:
        adjustments.append(("adjustment", -draw("adjustment", unit, 7 * unit)))
    for kind, value in adjustments:
        row(kind, value, projects[0])
        total += value

    billed = index not in (0, 13, 14, 15, 17, 18)
    gap = None
    due = previous = payment = None
    if index in (19, 20, 24):
        gap = -1 if index == 24 else (-1, 1)[draw("sign", 0, 1)]
    if billed:
        summary = row("total", total - (gap if index == 19 else 0), control=True)
        if index == 21:
            # Identical amounts are no evidence of shared scope or identity.
            variant = design % 5
            if variant == 0:
                summary["account"] += "B"
            elif variant == 1:
                summary["invoice"] = invoice[1:]
            elif variant == 2:
                summary["period"] = f"{period[:4]}-{month%12+1:02}"
            elif variant == 3:
                for r in detail:
                    r["revision"] = "01"
                summary["revision"] = "02"
            else:
                summary["currency"] = "GBP" if currency != "GBP" else "USD"
    if index in (5, 20):
        previous = draw("opening", 20 * unit, 90 * unit)
        payment = -draw("paid", 2 * unit, previous - 1)
        due = total + previous + payment
        row("prior balance", previous, control=True)
        row("payment applied to prior balance", payment, control=True)
        row("amount due", due - (gap or 0), control=True)

    tables = []
    if multi and billed:
        if index in (6, 7, 11, 19, 22):
            # Split by disjoint project, except for the deliberate overlap.
            if index == 22:
                parts = [detail[:1], detail[1:]]
            else:
                parts = [[r for r in detail if r["project"] == p] for p in projects]
            for part in parts:
                tables.append(dict(role="detail", rows=part))
        else:
            tables.append(dict(role="detail", rows=detail))
        tables.append(dict(role="summary", rows=check))
    else:
        tables.append(dict(role="detail", rows=detail + check))

    positive = evidence in ("auto", "one", "two")
    truth = dict(evidence=evidence, family=family, currency=currency, period=period,
                 difficulty="ordinary" if index < 6 else "challenging", answers=answers,
                 amount=money(total * factor) if positive else None,
                 authority=("billed" if billed else "lines") if positive else None,
                 due=money(due) if positive else None, gap=money(gap),
                 current=money(total * factor), previous=money(previous), payment=money(payment),
                 selected=chosen, factor=factor)
    return dict(id=cid, design=design, index=index, truth=truth,
                data=dict(tables=tables, style=style, marker="pvt-" + cid[2:18]))
