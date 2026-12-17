# Stress lab

A local experiment in financial decision quality. Six fictional businesses share a 2025 calendar. None of the amounts are customer results. The historical April and June demos run independently.

## Two-minute tour

Run these in the repository root with Python 3.10 or later. The first command populates Study. The demo server also works without that batch.

```sh
python3 stress.py full
python3 dashboard.py --demo --port 8790
```

1. Open [Year](http://127.0.0.1:8790/lab). The default is exploratory seed 2. The headline ranks the selected company or the whole matrix. The four annual totals always cover all six. Choose a metric and open a cell. A dash indicates unavailable evidence.
2. In [Blind replay](http://127.0.0.1:8790/lab#blind), read the contract, reported usage, costs and quality limits. Select an intervention or hold, choose a delay and commit. A new case uses a private random seed outside the public sets. Only cases offering a choice are sampled. Cedar draws start in quarter-opening months.
3. Compare the locked result with the optimizer. Jump to divergence, move the delay control, and compare re-optimization with the same original action. Restore your choice. Inspect evidence to find the exact revisions behind a change in advice. Pin up to eight local comparisons. Pin requests live in browser storage, blind decisions in private/stress/blind.sqlite3. Preserve both to reopen blind pins. Export JSON for a portable record.
4. In [Study](http://127.0.0.1:8790/lab#study), open the worst loss and the largest regret. Compare full policies in each case. From a public case, edit approval delay, rollout, fees, demand, reporting lag, quality or budget. Add overlapping shocks or remove all incidents. Preview and reset affect only the current fork. Forecast demand changes assumptions while shocks change observations. An impossible goal overrides the budget to 20%.
5. Print Study on A4. The detailed tables remain in the browser. Public case URLs select the canonical cutoff. Pin edited variants or export them before leaving the page.

## Reproduce and audit

```sh
python3 stress.py quick
python3 stress.py dev
python3 stress.py full --reset
python3 stress.py case 73106 1 2
python3 stress.py full --out private/second
python3 stress.py compare private/stress/full/report.json private/second/report.json
python3 verify_stress.py
python3 -m unittest discover -s tests
```

Use zero-based company numbers in the order below and calendar months 1–12. The demo seed is 2, development seeds are 1, 3, 13 and 42, and the frozen evaluation covers 73101 through 73120 inclusive. Keep these evaluation seeds for replication only. Register a new untouched set before testing any revised policy. Scenario edits and blind draws never enter these estimates.

The CLI writes to private/stress/MODE by default. Ctrl+C cancels a batch. Rerun to reuse intact per-seed files, or use --reset for fresh generation. Use different --out folders for simultaneous experiments. The dashboard never starts an evaluation. Each write replaces one file atomically. A failed run can leave a previous complete report in place. Check manifest.json against the report hash before sharing results. Clear browser site storage to discard pins. Deleting the separate blind database after stopping the server irreversibly removes blind history.

The canonical report.json stores body and its SHA-256 digest. The protocol fingerprints source files and settings. Timing, Python and source revision are in manifest.json. policies.csv contains controlled labels and integer USD cents, one row per policy and month. Compare uses the intersection of annual seeds, second minus first. The optional verifier independently prices each recorded unit total, checks carry, fees, service and exposure, then replays every decision against the saved report. It shares the execution model for traffic. It cannot validate the realism of that model.

## Commercial assumptions

| Company | Synthetic monthly settlement in USD | Budget |
|---|---|---|
| 0 Northstar Support | $0.01 per normalized unit | $150 per day |
| 1 Fieldwork Studio | $3,200 including 340,000 credits, then $0.06 per credit | $4,100 |
| 2 Orchard Commerce | $0.10 for the first 220,000 units, then $0.06 | $31,500 |
| 3 Relay Systems | Greater of $4,050 or $0.01 per unit, less a $25 June credit | $4,650 |
| 4 Cedar Research | $5,400 prepaid at quarter opening for 970,000 credits, then $0.05 per incremental excess credit. Unused pool expires | Opening payment plus $650 |
| 5 Harbor Services | 40 seats in Q1, then five more per quarter at $30 per seat per month, plus $0.01 per unit | Seats plus $134 per day |

Only the modeled usage counts are normalized. No provider token conversion is implied. Routine calls use eight units, six during efficiency growth. Verified duplicates cost eight, customer replies and necessary retries five, eligible rerouted calls three. Known rate multipliers convert these to tariff units before applying the contract. This convention also consumes included credits faster. The higher active multiplier wins. Repeated incidents of the same traffic type use the last active entry. Timing and intensity are bounded and effects end at month close.

Realized usage rounds daily to whole units, half up. Projections use fractions and round the remaining total to the nearest unit, ties to even. Allocation uses whole calls at execution. Money settles in integer cents. Percentage-scaled fees and budgets truncate fractional cents. The timeline includes the month's fixed commitments, incremental usage and any activated setup fee. Payment is assumed due at the stated billing period, with no transaction-level bank ledger, taxes, FX or financing. Reducing utilization inside a flat commitment can produce zero financial benefit.

## Evidence and choices

A day means a completed UTC service day. Report timestamps are end-of-day integer offsets. A revision is visible only at its recorded day plus configured lag. Announced discount expiration is known six days ahead. A surprise increase is known on its effective date. A missing current-cycle day causes abstention. A later backfill can restore eligibility. The generator keys external demand and each event stream independently. It includes 56 prior days for weekday estimation and excludes them from scoring.

The first daily origin is day 7 and the last is the penultimate close. No-action forecasts use the cycle mean, seven-day mean, seven-day P25 and P75, seven-day median or eight observations per matching weekday. Missing seasonal history makes that method unavailable. Forecasts settle projected consumption with announced terms. Neither future truth nor incident labels enter the decision function.

Each policy can request one monthly portfolio. The June and lab paths share allocation and ranking. The menu is hold, remove verified duplicates, switch eligible routine traffic or do both in that order. Protected traffic and genuine retries cannot move. Caps are 550 skips and 1,400 switches daily. Each activated action costs $60 or $140 respectively. A failed rollout can still cost its fee. Activation is the next service day plus one approval day by default, deliberate delay and zero to two days of synthetic slippage. An expired request costs nothing. Adoption scales the 85% planned rollout by a realized 60–100% or zero for failure. Switching requires a seven-day quality minimum of 95% and maximum p95 latency of 450 ms. Daily breaches suspend routing. Service preservation is assumed by construction. Successful outcomes equal routine plus protected calls.

- None keeps original traffic. Threshold attempts eligible duplicate removal at 105% of budget.
- Incumbent minimizes projected excess, then number of changes, burden and projected total. Confirmation waits for consecutive positive recommendations unless waiting loses projected feasibility. Consecutive recommendations may differ.
- Each full policy carries its own quarterly usage. Interventions expire at month end. Future demand and eligibility do not adapt to past interventions. There is no persistent workforce or adoption learning.
- An isolated fork starts at the incumbent request or an eligible observation closest to seven days left. Without any eligible origin it is unscored. Each choice starts with identical balances. Pooled cases run through quarter end with no further action. Otherwise forks end at month close. The chart always shows one month. Best tested means cheapest eligible immediate choice at that cutoff, enumerated with the same execution rules. It is not a global optimum over dates.
- Delay changes the requested day. Slippage is sampled by scheduled day, so waiting one day can sometimes advance actual activation. Re-optimization uses the later book. Sensitivity tables rebuild advice on a finite one-input grid. They cannot exclude additional boundary changes between tested values.

## Read the metrics

For a policy, all-in cost is the bill plus setup. Net benefit is no-action cost less policy cost. Exposure is the positive part of cost less budget. Reduced exposure is baseline exposure less policy exposure. Equal-company benefit averages each company's aggregate benefit divided by its baseline. Cost per success divides total cost by preserved outcomes. Invoice amounts, budget gaps and normalized units are separate quantities.

Harm is negative net benefit in an eligible fork. Regret is chosen cost less the lowest tested cost. A missed opportunity is a hold with a cheaper tested alternative. Avoidable exposure uses the sum of budgets through the fork horizon. Signed delay cost is delayed cost less immediate cost. Negative values favor delay. Never sum overlapping fork opportunities as annual benefits. Tail statistics use sorted observed cases. Annual policy comparisons are paired by seed. The runs describe scenario dispersion, without a real-world confidence interpretation.

At each matched horizon, signed bias is average forecast minus realized no-action close. MAE averages absolute errors. WAPE divides their sum by summed absolute closes. Zero denominators are unavailable. Compare coverage before ranking methods. A warning is a strict projected breach before the first actual strict breach. Equality is within budget. A cycle episode counts any eligible warning once. Daily scores count every eligible origin. No eligible observation means uncovered. Precision divides true positives by warnings, recall by actual breaches and false-positive rate divides false positives by non-breaches. Lead is days from first correct warning to crossing. Actionable lead subtracts the next day and expected approval delay. Actual slip is unknown then. The display counts nonnegative actionable leads. Repeated origins are correlated.

## Browser verification

The runtime needs only Python. The optional browser suites require locally installed Playwright and Chromium. Set CHROMIUM to the executable, SHOTS to an existing screenshot directory and DEMO_PORT to the local demo port. Use a disposable archive for browser checks, since replay actions write local state. Run node tests/stress.cjs after the full batch. Set AXE to a local axe.min.js for automated accessibility checks and PDF_PYTHON to a Python interpreter with pypdf for print verification. The browser checks do not substitute for assistive-technology review or user testing.

### Replay compatibility

New decisions store the committed result and a version bound to pricing, simulation and replay sources. Reopening the original choice reads that receipt. A changed delay creates a separate calculation. Older unversioned records remain intact and require the release that produced them. Never delete or overwrite an old database to make a new version open it.
