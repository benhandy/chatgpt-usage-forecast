# How yawn.spend compares plans

The planner replays one closed service period with alternative decisions. The observed charge never changes. A forecast for a future period requires independent assumptions about demand and terms. This replay is separate from the experimental [annual risk study](risk-results.md).

## Reproduce the optimization

Run from a source checkout with Python 3.10+.

```sh
python3 - <<'PY'
from opportunities.fixtures import demo
from opportunities.service import book
from opportunities.portfolio import solve
view = book(demo(), '2025-07-01')
result = solve(view, dict(budget=7300000000, reserve=0, ceiling=None, exclude=[]))
print(result['combinations'], result['fits'])
for goal, plan in result['plans'].items():
    if plan is not None:
        print(goal, plan['net'], [(p['id'], p['action']) for p in plan['items']])
PY
```

All money is integer micro-USD. Use a fresh, server-validated book. Budget, desired reserve and optional ceiling on baseline setup must be nonnegative. Exclusions are unique record IDs. An excluded workflow still incurs its original charge. A reserve above budget can make the goal impossible.

Only independent changes with positive net benefit that pass the [evidence checks](opportunities.md) compete with doing nothing. Each workflow record receives at most one action. When a change combines duplicate removal and model switching, only remaining calls can switch. Ineligible records, shared charges and unallocated spending stay in the total.

**Estimated reduction** (`net`) is the reduction in service charges less setup. **Remaining budget** (`headroom`) is the budget after any requested reserve minus the modeled bill including setup. The plan meets the target if this balance is zero or positive. An extra millionth of a dollar above that balance would break the target, assuming other inputs stay fixed.

## Order of preference

1. **Fewest changes** (`fewest`, the default) ranks plans that meet the target by number of records changed, then lower setup, then higher net reduction. The next distinct rank on that scale is `alternative`, when available.
2. **Largest reduction** (`largest`) maximizes net reduction, then minimizes changed records and setup. Even when no plan fits, this gives the closest achievable result.
3. **Smallest worst-case gap** (`downside`) minimizes the worst amount over target across the baseline and four [tests](opportunities.md#reproduce-the-calculation). Each test applies the same change in assumptions across all selected records. Ties prefer fewer changes, lower setup, then higher baseline net reduction. The double setup test shows the risk if prices rise. It grants no permission to exceed the setup limit.
4. **Lowest setup for a larger reduction** (`step`) considers plans that meet the target and strictly improve on the net reduction from `fewest`. It chooses the lowest setup, then the highest net reduction, then the fewest changed records. Setup can even fall if changing more workflows is cheaper. This option is absent if no plan fits, none improves on `fewest`, or the winner is already `largest`. Other objectives can still select the same actions. Each approval keeps its original objective.

### What would another $20 buy at Harbor?

Five of Harbor's 16 combinations meet the $7,300 target under the original assumptions. These four distinct selections illustrate the trade-offs.

| Selection | Changed workflows | Setup | Reduction after setup | Modeled bill | Remaining budget | Over budget at 75% of planned rollout |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fewest changes | 2 | $120 | $652 | $7,288 | $12 | $181 |
| Lowest setup for a larger reduction | 3 | $140 | $776 | $7,164 | $136 | $93 |
| Next two-workflow option | 2 | $220 | $737 | $7,203 | $97 | $142.28 |
| Largest reduction and smallest tested shortfall | 3 | $240 | $861 | $7,079 | $221 | $54.28 |

The default switches eligible support triage requests to a cheaper model and removes duplicate invoice extraction requests. Adding Daily digest removes another 1,200 duplicate requests, reducing service charges by $144 for $20 more setup. That improves the estimated result by $124 without switching more calls. All four selections leave 3,000 protected requests in the affected workflows untouched.

The $220 option keeps the work to two workflows, but also switches 2,500 invoice extraction calls after duplicate removal. The $240 plan combines that switch with the Daily digest change. It has the smallest tested shortfall, yet still misses by $54.28 at slower adoption. These tests have no assigned probabilities. No simulation establishes actual savings.

### Can any plan fit with slower adoption?

For each allowed combination, repeat the calculation with each workflow's planned adoption percentage multiplied by 0.75 and rounded down to a whole percentage point. Subtract the resulting bill, including setup, from the budget after reserve. `bestSlowHeadroom` is the largest of those balances, including the option to change nothing. A negative value proves every allowed combination misses the target in this test. The best result for this single test can come from a different plan than any displayed winner. An incomplete search returns `null`.

## Completeness and limits

The deterministic search visits assignment histograms. Two records can share a histogram only when the same ordered set of choices yields identical setup, net and four stressed net amounts. Each histogram receives its exact multinomial weight. Within each group, assignment uses ascending stable IDs and action keys. Groups are traversed by increasing histogram count, then first record ID. Ranking ties retain the first occurrence. All verdicts and reconstructed actions use the original row evidence.

The first pass can count a whole branch without visiting its leaves. For every remaining group, bound setup, net reduction and the slower rollout reduction independently, including the option to do nothing. Use an attainable reference assignment inside the ceiling. If the entire branch respects the ceiling, cannot fit and strictly loses to the reference on net reduction, there are still two risks to check. The branch must also lose the best slower rollout and the best worst case. A bound on slower reduction below the reference’s worst reduction proves both. Count the remaining assignments with their full weight. Strict inequalities preserve ties. No previous request or saved plan is used as a shortcut. Tight fee constraints or low targets can still require enumeration.

The first pass establishes the exact reduction to beat and computes the assignment counts once. The optional `step` comparison makes at most one more pass over those same bounded groups. A distinct winner must cost less to set up than `largest`. At that fee the maximum reduction already wins both tie-breaks. A branch also stops if even the highest possible net reduction from all remaining records cannot beat `fewest`. This answers a specific cost question without storing every plan or assigning subjective weights to risk and effort.

- **fit** counts feasible assignments within the setup ceiling and reports which meet the budget after reserve. Total combinations count assignments after exclusions but before the ceiling. Counts above the browser's safe integer range use decimal strings.
- **infeasible** means the exact supported search produced no fit. The fewest slot shows the minimum achievable central shortfall, tied by burden and fees.
- **unsupported** means the book lacks an eligible USD contract to price even the baseline.
- **limited** means more than 256 active records or 800,000 assignment histograms. No optimum or impossibility claim is made. Narrow the scope with explicit exclusions. Their bills remain in the total.

Run `python3 -m unittest discover -s tests -p 'test_portfolio_math.py'` for fixed examples, a generated row-by-row enumerator with an independent tariff calculation, and an exact 60-account multiplicity check.
