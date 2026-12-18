# How much should we change?

A workflow recommendation holds every other charge fixed. It replays a closed bill under the supplied contract, assumes steady demand and successful outcomes, and charges setup in the first period. All example results below are fictional estimates. No traffic moves.

## Reproduce the decision

From the checkout, run the [local app](../README.md) and generate a fictional case with fresh dates in a new directory.

```sh
mkdir trial-example
python3 -m evidence.follow baseline --strict > trial-example/qualified.json
python3 -m evidence.follow baseline > trial-example/regression.json
```

Open [Workspace](http://127.0.0.1:8765/workspace), choose the qualified file and **View spending analysis**. The original $7,940 bill exceeds $7,300 by $640. Moving all 8,000 eligible Support triage calls leaves the bill $148 over. The plan farther down also considers other records.

Set **Planning budget** to 7640. Keep the reserve at zero. Open Support triage. The recommendation aims to disturb the fewest original calls while covering $300. Compare it with Full, return to the recommendation, then enable **Allow for slower adoption**.

| Planned share | Changed calls | Whole bill after setup | Bill if only ¾ happens |
|---|---:|---:|---:|
| Keep | 0 | $7,940 | $7,940 |
| 10% | 800 | $7,980.80 | $7,998.56 |
| 17% | 1,360 | $7,939.36 | $7,968.96 |
| 67% | 5,360 | $7,643.36 | $7,744 |
| **68%** | **5,440** | **$7,637.44** | **$7,738.08** |
| 90% | 7,200 | $7,507.20 | $7,643.36 |
| **91%** | **7,280** | **$7,501.28** | **$7,637.44** |
| 100% | 8,000 | $7,448 | $7,596 |

At 68%, 272 calls return to the original model for another attempt. Service costs $797.44 plus $100 setup. The $302.56 reduction leaves just $2.56. Full would lower the bill another $189.44 but move 2,560 more calls. Change the goal to **Lower the first bill** to prioritize that larger reduction.

At a slower pace, 91% planned becomes 68% achieved. The next smaller plan reaches only 67% and misses by $3.36. A later start or more retries can still break the budget. **Check the math** shows these separate scenarios. A scenario has no assigned likelihood.

Open the regression file separately. A previously successful test fails. Keep the current model even if a hypothetical switch looks inexpensive. [Quality checks](workflow-review.md#quality-is-a-constraint) require fresh, independent representative tests and matching pricing. These gates cannot validate the operator’s attestations or establish real-world quality.

## What the system optimizes

- The [adviser](../opportunities/advice.py) prices every whole percentage through the supplied cap for each permitted action. It compares doing nothing, a model switch, verified duplicate removal and a combination excluding overlap. Fixed fees, price tiers, paid allowances and rounded retries can make later steps worse. A rollout percentage applies during active days. The engine rounds the original affected counts down and returns to the original model up.
- With an explicit target, including zero, use budget minus reserve. Keep wins if the reconciled bill fits. Otherwise fit ranks first, then fewer distinct original calls changed, fewer switched, lower setup, larger planned net, lower percentage and stable identifiers. Returned attempts never increase the affected cohort. If no step fits, report the closest supported positive reduction and remaining gap.
- With no budget, or by explicit choice, maximize positive net reduction. For ties prefer fewer affected, fewer switched, lower setup, lower percentage and stable identifiers. Zero improvement cannot beat Keep. The slower option reprices the whole contract at the planned percentage and at three quarters rounded down. Budget fit requires both to fit. Savings and partial results maximize the smaller of the two reductions.
- Each record is independent. The summary orders single interventions within the provider filter. Above 256 priced records the app offers individual calculations and withholds a global ranking. The separate [portfolio search](portfolio.md) compares combinations at the supplied limits. Do not add standalone figures or infer that a manual preview changes the portfolio.
- The [review boundary](../opportunities/recommendation.py) reconstructs the result from validated evidence, objective, scope and limits. A manual choice remains a preview and must independently pass strict review. Uploaded preview handles are local to their session. Dismissing a review discards the handle, and the registry enforces quote expiry. At most 64 recent handles are kept per active upload. [Saved simulations](approval.md) and [later bill checks](follow.md) remain separate. No simulation verifies savings.
- Local finance briefs use export-local record numbers. JSON schema `finance-3` omits private labels and includes standalone decisions separately from the plan. CSV adds `standalone_*` fields. The built-in historical example retains its original named data and JSON format. Treat the amounts, dates, fingerprints and distinct approval receipts as sensitive. The alias map stays in the local view.

## Verify locally

```sh
python3 -m unittest discover -s tests -p 'test_advice.py'
python3 -m unittest discover -s tests -p 'test_recommendation.py'
```

The tests include an independently computed small grid, seeded contracts, blocked switches, delayed starts, disappearing gains from rounding, exact quote scope, isolation and archived recovery. [Full verification](../CONTRIBUTING.md#reproduce-the-release-checks) also covers browser interactions, redacted exports and the other products in this repository.
