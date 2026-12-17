# How a workflow portfolio is chosen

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

Only independent, positively priced improvements that pass the [existing evidence gates](opportunities.md) compete with doing nothing. One workflow record receives at most one action. A combined choice is explicitly repriced after adjusting for overlapping opportunities. Frozen non-eligible records, shared charges and the unallocated balance stay in the total. A plan's **net** equals the reduction in service charges less setup. **Headroom** equals budget minus reserve minus modeled bill including setup. A nonnegative headroom is a central fit. If headroom is positive or zero, one additional millionth above that margin breaks the target, assuming other inputs stay fixed.

## Order of preference

1. **Fewest changes** ranks fitting baskets by number of records changed, then setup, then higher net benefit. The alternative is the next distinct rank on that scale. It is absent when there is no distinct fitting alternative.
2. **Largest reduction** maximizes net benefit, then minimizes changed records and setup. A missed goal still shows the largest possible improvement.
3. **Downside protection** minimizes the maximum positive shortfall across the baseline and four [sensitivity scenarios](opportunities.md#reproduce-the-calculation). Each scenario applies the same shock to the entire basket. Ties prefer fewer changes, lower setup, then higher central net benefit. Double setup illustrates what happens if the quote is exceeded. This is a stress case, not authorization to exceed the setup ceiling.

For example, Harbor has 16 combinations, five central fits. The smallest solution routes triage but **only deduplicates** invoice extraction. Net benefit is $652 after $120 of fees. The modeled $7,288 leaves $12 headroom, yet 75% adoption leaves a $181 shortfall. The next two-record solution nets $737 after $220 setup. Even the best combination at slower adoption misses by $54.28. These scenarios have no calibrated probability. No simulated choice establishes savings.

### Can any plan fit with slower adoption?

For each allowed combination, repeat the calculation with each workflow's planned adoption percentage multiplied by 0.75 and rounded down to a whole percentage point. Subtract the resulting bill, including setup, from the budget after reserve. `bestSlowHeadroom` is the largest of those balances, including the option to change nothing. A negative value proves every allowed combination misses the target in this test. The best result for this single test can come from a different plan than any displayed winner. An incomplete search returns `null`.

## Completeness and limits

The deterministic search visits assignment histograms. Two records can share a histogram only when the same ordered set of choices yields identical setup, net and four stressed net amounts. Each histogram receives its exact multinomial weight. Within each group, assignment uses ascending stable IDs and action keys. Groups are traversed by increasing histogram count, then first record ID. Ranking ties retain the first occurrence. All verdicts and reconstructed actions use the original row evidence.

- **fit** counts feasible assignments within the setup ceiling and reports which meet the budget after reserve. Total combinations count assignments after exclusions but before the ceiling. Counts above the browser's safe integer range use decimal strings.
- **infeasible** means the exact supported search produced no fit. The fewest slot shows the minimum achievable central shortfall, tied by burden and fees.
- **unsupported** means the book lacks an eligible USD contract to price even the baseline.
- **limited** means more than 256 active records or 800,000 assignment histograms. No optimum or impossibility claim is made. Narrow the scope with explicit exclusions. Their bills remain in the total.

Run `python3 -m unittest discover -s tests -p 'test_portfolio_math.py'` for fixed examples, a generated row-by-row enumerator with an independent tariff calculation, and an exact 60-account multiplicity check.
