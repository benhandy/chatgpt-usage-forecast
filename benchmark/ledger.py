"""Fictional billing facts. No application imports, binary floating point or locale dependence."""

import hashlib
import random
from decimal import Decimal as D

SEED = "clear-sky-ledger-2026.12-v1"
FAMILIES = (
    "invoice", "payables", "reseller", "cloud", "usage-cost", "subscription",
    "prepaid", "commitment", "credit-memo", "amendment", "multi-entity", "consolidated",
)
STYLES = {
    "dev": ("Arbor", "Beacon", "Canopy", "Delta", "Echo", "Fable", "Garden", "Hollow"),
    "eval": ("Iris", "Juniper", "Kelp", "Linen", "Mosaic", "North", "Olive", "Pine"),
    "final": ("Quartz", "Reed", "Sail", "Thistle", "Unity", "Vista", "Willow", "Zinc"),
}
HOLD = {
    "mismatch": "disputed", "missing": "incomplete", "duplicate": "disputed",
    "mixed": "incompatible", "sections": "incompatible", "revision": "incompatible",
    "unsafe": "unsafe", "support": "incomplete", "near": "incomplete",
    "paid": "incomplete", "unknown": "incomplete",
}
AUTO = {
    "lines": "lines", "cents": "lines", "billed": "billed", "reported": "reported",
    "credit": "billed", "due": "billed", "scoped": "billed", "list": "lines",
    "fractional": "lines",
}
ONE = {"scale", "dual"}


def fact(split, layout, index, mode, currency="USD"):
    """Return a JSON-safe manifest. All row values are major units except ambiguous scale."""
    serial = f"{split}-{layout:02}-{index:02}"
    digest = hashlib.sha256(f"{SEED}/{serial}".encode()).hexdigest()
    rng = random.Random(int(digest, 16))
    family = FAMILIES[layout % len(FAMILIES)]
    org = STYLES[split][(layout + index) % 8] + " Works"
    invoice = "I-" + digest[:9].upper()
    month = f"{rng.randint(2024, 2026)}-{rng.randint(1, 12):02}"
    disposition = HOLD.get(mode, "one" if mode in ONE else "auto")
    expected = "hold" if mode in HOLD else ("lines" if mode in ONE else AUTO[mode])
    answer = None
    if mode == "dual":
        answer = rng.choice([1, 2])
    if mode == "scale":
        answer = rng.choice(["major", "cents"])
    places = {"JPY": 0, "KWD": 3}.get(currency, 2)
    precision = 5 if mode == "fractional" else (0 if mode == "scale" else places)

    def money(units, digits=precision):
        return format(D(units).scaleb(-digits), "f")

    rows = []
    count = rng.randint(3, 5)
    for n in range(count):
        project = "AB"[n % 2]
        units = rng.randint(500, 249999)
        if precision == 5:
            units = units * 1000 + rng.randint(1, 999)
        role = "charge"
        if mode in {"due", "credit"} and n == count - 1:
            role, units = "credit", -rng.randint(60, 399)
        elif mode == "due" and n == count - 2:
            role, units = "tax", rng.randint(100, 999)
        elif family == "credit-memo" and mode not in {"due", "credit"}:
            role, units = "credit", -units
        if mode == "paid":
            role = "payment"
        elif mode == "support":
            role = "usage"
        code = currency
        if mode == "mixed" and n == count - 1:
            code = "EUR" if currency == "USD" else "USD"
        statement = invoice
        if mode in {"sections", "revision"} and project == "B":
            statement += "-B"
        alt = units + rng.randint(5, 400)
        if mode == "dual" and rng.randrange(2):
            alt = units - rng.randint(5, 400)
        rows.append(dict(id=f"L-{digest[9:15].upper()}-{n+1}", project=project,
                         date=f"{month}-{n+6:02}", role=role, amount=money(units),
                         alt=money(alt), currency=code, statement=statement))
    if mode == "duplicate":
        rows[-1] = rows[-2].copy()
    divisor = D(100 if answer == "cents" else 1)
    subtotals = {p: str(sum(D(r["amount"]) for r in rows if r["project"] == p) / divisor)
                 for p in ("A", "B")}
    total = sum(map(D, subtotals.values()))
    printed = residual = due = opening = payment = None
    if expected == "billed" or mode in {"mismatch", "duplicate", "missing"}:
        printed = str(total)
    if mode == "mismatch":
        residual = money(rng.choice([-1, 1]))
        printed = str(total - D(residual))
    if mode == "due":
        opening = money(rng.randint(4000, 20000))
        payment = money(-rng.randint(50, 3999))
        due = str(total + D(opening) + D(payment))
    if mode == "missing":
        rows[-1]["amount"] = ""
    if mode in {"mixed", "paid", "support", "revision", "sections", "near", "unknown",
                "unsafe", "missing", "duplicate"}:
        total = None
    return dict(id=serial, split=split, layout=layout, index=index, mode=mode, org=org,
                family=family, month=month, invoice=invoice, currency=currency, rows=rows,
                marker="private-" + digest[-16:], total=None if total is None else str(total),
                due=due, opening=opening, payment=payment, printed=printed, residual=residual,
                subtotals=subtotals, disposition=disposition, expected=expected, answer=answer,
                mix="ordinary" if mode in {"lines", "reported", "billed", "credit", "due",
                                           "list", "cents", "dual"} else "challenge")
