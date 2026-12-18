# Which workflow should change first?

For uploaded and configured sources, [strict workflow review](workflow-review.md) adds zero-loss, validation and precision requirements to the historical checks below. The original example and historical calculations in this guide reproduce the legacy benchmark.

Use **All workflow decisions** from [Overview](workspace.md) to investigate individual rules. Start with **Support triage**. Research spends more, but the included pool keeps its bill flat. Triage has paired quality evidence and a lower invoice after setup. The standalone list ranks the best positive change for each independent contract by modeled net benefit, then spend and stable row ID. It keeps blocked and uneconomic cases visible.

## Run a local replay

From the repository root, print the ranked JSON report or run the dashboard. The built-in example replays June 2025 at the July 1 close. All prices, models, accounts and evaluations are fictional.

```sh
python3 -m opportunities
python3 dashboard.py --demo --port 8766
```

For a separate file, use an empty private directory. The template includes every field and a complete paired evaluation. Imported snapshots use the current UTC date. Expect the historical template to be blocked as stale. Never move dates forward to make evidence pass.

```sh
umask 077
mkdir -p private
python3 -m opportunities --template > private/scenario.json
python3 -m opportunities --file private/scenario.json
python3 dashboard.py --demo --opportunities private/scenario.json --port 8766
```

Stop the first server with Ctrl+C before reusing the port. The file applies only to the opportunity inbox. Other demo views remain synthetic. The server rereads the file on each inbox operation. Replace the whole file atomically. Use a maximum of 16,000,000 bytes. Scheduled refresh and sync are disabled for this mode.

## Check the decision by hand

| Support triage | Calculation | Cost |
|---|---|---:|
| Baseline | 10,000 calls × $0.12 | $1,200 |
| Protected | 2,000 calls × $0.12 | $240 |
| Candidate | 8,000 calls × $0.04 | $320 |
| Additional fallback | 400 calls × $0.12 | $48 |
| New service charge | $240 + $320 + $48 | $608 |
| Net improvement | $1,200 − $608 − $100 setup | **$492** |

At $592 setup the change breaks even. At $700 it loses $108. Across the demo, invoice extraction contributes another $245 and duplicate suppression in the daily digest contributes $124. The resulting scenario is $7,940 − $861 = $7,079 against a $7,300 budget. This assumes all three picks run together. Approval status has no bearing on this estimate.

Check the quality gates, compare sensitivity cases, then preview and approve a [local shadow rule](shadow.md). A shadow approval never changes real traffic or limits. Use [owner review](review.md) to track an investigation separately. Compare actual charges against the [invoice ledger](operations.md) before interpreting any difference.

## Supply operator evidence

A bare [spend-1 document](evidence.md) works for exploration. To model actions, supply exactly three top-level keys.

| Key | Required value |
|---|---|
| `evidence` | Complete spend-1 document. Service amounts and the comparable statement use **major currency units as decimal strings**, e.g. `"1200.00"`. |
| `terms` | Object keyed by evidence row ID. Omit entries without defensible terms. Use an empty object for reporting only. |
| `budget` | Window budget in integer **millionths** of the declared currency, or null. For $7,300 use `7300000000`. |

The report preserves decimal strings in evidence totals. Row amounts, plan prices, bridge components and portfolio amounts use integer millionths. The dashboard rejects inexact conversions and unsafe display values. Use the evidence CLI for finer precision.

Only the `OpenAI` / `API` and `Anthropic` / `Claude Console` pairs qualify for local gateway simulation. A provider label establishes no permissions. Enterprise seats, provider summary exports and allocated shares cannot establish actionable workflow evidence. Never split a shared contract into artificial accounts to create a recommendation.

Each modeled row needs a directly attributed or mapped workflow, owner and model. It must cover the entire settlement period and be the sole row for its provider, product and account. Both the exclusive end and recording date must be within seven days of evaluation. The USD statement must match total charges exactly and repricing must reproduce the entire row amount. These checks cannot establish completeness or authenticate an invoice.

Supply positive requests (up to one billion) and distinct successful business outcomes. Include explicit protected, eligible, duplicate, overlap, retry and failure counts, even when zero. Exclude protected work from both actions. Separate redundant calls from genuine retries. Count each successful business ID once. Preserve stable IDs for longitudinal owner review and increment the source revision with every new snapshot. A different source starts a separate review history.

## Contract fields

Every listed field is required per terms entry. Numeric inputs are nonnegative integers up to 10¹². All monetary inputs here are micro-USD. Use the same contract unit for both models. For example, a rate of 10,000 with 12 baseline units and four candidate units prices calls at $0.12 and $0.04. Token counts alone cannot establish this conversion.

| Fields | Interpretation |
|---|---|
| `price`, `baseUnits`, `candidateUnits` | Positive rate per unit and positive weighted contract units per attempt. |
| `fixed`, `minimum`, `pool` | Fixed charge, minimum variable charge and included units. |
| `tier`, `tail` | First-tier unit threshold and marginal rate above it. Set both to zero to disable. A tier requires a zero pool. |
| `rollout`, `activationDays` | Adoption percentage 0–100 and delay 0–366 days. |
| `routeFee`, `cleanFee` | One-time setup charges applied only when the action changes at least one call. |
| `priorCalls`, `priorBaseUnits`, `priorPrice` | Comparable reference volume, units per attempt and unit price. Zero means observed zero. |
| `independent`, `attested` | Boolean attestations of a complete independent contract and of proven redundant work respectively. Only attested duplicates may be suppressed. |
| `region`, `fallbackBps`, `evaluation` | Residency label, fallback frequency in basis points (0–10,000) and paired evaluation object or null. Missing evaluations block routing. |

For routing, `evaluation` identifies the matching `workflow`, `baseline` model, distinct `candidate`, matching `region`, `dataset`, `rubric` and `tested` date (YYYY-MM-DD, within the past 30 days inclusive). Supply 40–5,000 unique `pairs`. Each has an opaque `id`, boolean pass results `base` and `candidate`, a boolean `critical` failure flag, positive integer `baseMs` and `candidateMs`, and integer `fallbackMs` (zero when unused). Each duration is capped at 3,600,000 ms.

The candidate must pass at least 95%, lose at most two percentage points against baseline, have no critical failure and keep nearest-rank p95 including fallback time at or below 450 ms. The share with positive fallback time must exactly equal `fallbackBps`. These are screening thresholds. They do not prove statistical equivalence, task coverage or regional compliance. A routing failure can still leave a valid duplicate-only action.

## Reproduce the calculation

The [engine](../opportunities/engine.py) compares holding steady, suppression, routing and a combined action when supported. With D calendar days in the period, it assumes uniform demand and a shared adoption cohort.

```text
f = rollout / 100 × max(0, D − activationDays) / D
skipped = floor(duplicates × f)                          if cleaning, else 0
moved = floor((eligible − overlap if cleaning else eligible) × f) if routing, else 0
fallbacks = ceil(moved × fallbackBps / 10000)
oldUnits = requests × baseUnits
newUnits = (requests − skipped − moved + fallbacks) × baseUnits + moved × candidateUnits
variable(U) = max(0, U − pool) × price
tieredVariable(U) = min(U, tier) × price + max(0, U − tier) × tail
bill(U) = fixed + max(minimum, applicable variable charge)
net = bill(oldUnits) − bill(newUnits) − applicable fees
remainingExposure = max(0, total charges − sum of positive picks − budget)
```

Freed units can have zero dollar impact. The variance bridge starts with prior volume × prior units × prior rate, then substitutes current volume, price and units in that order. The residual reconciles the result to actual charges, including nonlinear contract effects. Attribution depends on substitution order.

Sensitivity reruns the selected action with one change at a time. It uses 75% of rollout rounded down to an integer percent, two additional delay days, ten percentage points more fallbacks capped at 100%, or doubled setup charges. These scenarios carry no probability. The separate [risk study](risk.md) evaluates forecast interventions on synthetic histories. It does not validate a particular routing recommendation.

## Trust boundary

Keep this on a trusted single-user machine. Loopback and request checks provide no user authentication. Anyone with local access may inspect aliases, change files or issue approvals. Only use approved pseudonyms and metadata. Never include names, prompts, responses, secrets or raw logs. The standard report omits actor IDs, but templates, source files and explicit actor views may contain them. Restrict backups, stdout captures and the local databases under `private/forecast/` (`opportunities.sqlite3` for demo and `imports.sqlite3` for file-backed decisions).

The [service](../opportunities/service.py) computes offers from local evidence. The operator remains responsible for contract isolation, legitimate mappings, correct comparison cohorts, protected traffic and permission to experiment. No live provider calls, enforcement, notifications or verified savings follow from this analysis.
