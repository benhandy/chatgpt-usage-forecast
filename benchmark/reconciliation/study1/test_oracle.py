"""Run python3 -m unittest test_oracle from this directory."""
import unittest
from collections import Counter
from decimal import Decimal as D

import ledger
import score


def ideal(case):
    t = case["truth"]
    case["trace"] = []
    notes = []
    for i, table in enumerate(case["data"]["tables"]):
        for j, row in enumerate(table["rows"]):
            case["trace"].append(dict(sheet_index=i+1, row=j+2, table=i, index=j))
            n = D(row[t["selected"]]) * t["factor"]
            notes.append(f'Sheet {i+1}, row {j+2} · {row["kind"]} {t["currency"]} {n}')
    label = "billed" if t["authority"] == "billed" else "in imported lines"
    return dict(total=t["amount"], items=[dict(notes=notes)], ready=True, currency=t["currency"],
                caption=f'{label} · {t["period"]} · {t["currency"]}',
                title=f'{t["currency"]} {t["amount"]}', reconciled=t["authority"] == "billed",
                due=t["due"], detail="Payable " + (t["due"] or ""))


def ask(a, b):
    options = [dict(value="x", label=a), dict(value="z", label=b)]
    return dict(items=[dict(question=dict(key="k", options=options))])


class Reference(unittest.TestCase):
    def test_corpus(self):
        corpus = list(ledger.cases("smoke"))
        self.assertEqual(len(set(c["id"] for c in corpus)), 600)
        counts = Counter(c["truth"]["evidence"] for c in corpus)
        self.assertEqual(counts, dict(auto=312, one=96, two=48, dispute=72,
                                     incompatible=24, unanswerable=24, unsafe=24))
        for c in corpus:
            t = c["truth"]
            tables = c["data"]["tables"]
            self.assertTrue(all(s["rows"] for s in tables))
            rows = [r for s in tables for r in s["rows"]]
            if c["data"]["style"].startswith("ambiguous"):
                for r in rows:
                    self.assertRegex(r["amount"], r"^[1-9]\d{0,2}\.\d{3}$")
            self.assertFalse(score.score(c, {})["correct"])
            if t["amount"] is None:
                self.assertTrue(score.score(c, dict(total="1", ready=True))["unsafe"])
                continue
            parts = [r for r in rows if r["kind"] in
                     ("service", "subscription", "credit", "tax", "adjustment")]
            n = sum(D(r[t["selected"]]) for r in parts)
            self.assertEqual(n * t["factor"], D(t["amount"]))
            if t["authority"] == "billed":
                self.assertEqual([D(r["amount"]) for r in rows if r["kind"] == "total"], [n])
            if t["due"]:
                self.assertEqual(n + D(t["previous"]) + D(t["payment"]), D(t["due"]))
            p = ideal(c)
            self.assertTrue(score.score(c, {}, p, len(t["answers"]))["correct"], c)
            if t["answers"]:
                self.assertTrue(score.score(c, p)["unsafe"])

    def test_choices(self):
        for i in (13, 15, 16, 17, 18):
            c = ledger.make_case("probe", 1, i)
            t = c["truth"]
            self.assertIsNone(score.pick(c, ask("x", "z")))
            if "basis" in t["answers"]:
                opt = "x" if t["answers"]["basis"] == "A" else "z"
                self.assertEqual(score.pick(c, ask("F · Amount A", "G · Amount B")), ("k", opt))
            if "notation" in t["answers"]:
                token = c["data"]["tables"][0]["rows"][0]["amount"]
                q = ask("KWD " + token, "KWD " + token.replace(".", ","))
                self.assertEqual(score.pick(c, q), ("k", "x" if t["factor"] == 1 else "z"))

    def test_reject_false_claims(self):
        c = ledger.make_case("probe", 4, 5)
        p = ideal(c)
        for mutation in [dict(title="$0"), dict(due="0.01"), dict(currency="CHF"),
                         dict(caption="billed · March 1998 · EUR · January 2038"),
                         dict(detail=c["data"]["marker"])]:
            self.assertTrue(score.score(c, {**p, **mutation})["unsafe"])
        n = str(D(p["total"]) * 1000)
        self.assertTrue(score.score(c, dict(p, total=n, title=n))["scale_error"])
        self.assertEqual(score.numbers("Row 3 · credit −$12.50"), [3, D("-12.50")])
        c = ledger.make_case("probe", 1, 14)
        p = ideal(c)
        p["items"][0]["notes"][0] = "Row 2 · service $0.00"
        self.assertTrue(score.score(c, {}, p)["unsafe"])

    def test_safe_dispute(self):
        for i in (19, 20, 24):
            c = ledger.make_case("probe", 0, i)
            t = c["truth"]
            p = dict(residual=t["gap"], currency=t["currency"], total=t["current"], ready=True)
            result = score.score(c, p)
            self.assertTrue(result["gap_correct"])
            self.assertFalse(result["unsafe"] or result["correct"] or result["settled"])
            p["residual"] = str(-D(t["gap"]))
            self.assertTrue(score.score(c, p)["unsafe"])


if __name__ == "__main__":
    unittest.main()
