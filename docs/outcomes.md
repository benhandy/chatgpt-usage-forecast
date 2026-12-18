# Did the rollout work?

A support operation expected to save $302.56. Its next invoice lands exactly on plan. Should the team route more calls? Compare the two fictional invoices below. The charges are identical. The second contains a failure hidden by an unchanged pass count.

## Run the experiment locally

From the checkout in a POSIX shell, create an isolated directory. Python 3.10+ and the standard library are sufficient. This creates one fictional approval using the normal local quote and confirmation code. It refuses to reuse a directory.

```sh
app="$PWD"
demo="$(mktemp -d)/outcomes"
python3 -B -m evidence.outcome_examples "$demo"
cd "$demo"
python3 -B "$app/dashboard.py" --demo --port 8766
```

Use [Workspace](http://127.0.0.1:8766/workspace). Files are under the new directory's `cases/` folder. Keep its database private. A fresh run creates a new receipt, so keep files with their own run.

1. Choose `initial.json`, then **Check next invoice**. The saved simulation planned to switch 68% of eligible calls. Its $7,640 goal supersedes the source's $7,300 default for this comparison.
2. Choose `match.json` and **Use comparison**. The decision is to hold. Of 8,000 eligible calls, 5,440 switched and 272 returned. Another 2,000 were protected. There were no new failures in 600 fresh paired checks.
3. **Change next goal** to 7500 and preview it. Another 560 switches would reduce the next bill by $41.44. Open **Check the math** to see the adjacent alternative. The result leaves $4 of headroom and assumes unchanged demand, contract, scope and other costs. Requiring slower adoption to fit changes the proposal to 78%.
4. **Compare another invoice** with `critical.json`. A new critical failure outweighs the attractive charge. One gain elsewhere preserves the aggregate pass count. The handoff asks an owner to review restoring the previous setup.
5. Try `demand.json`. Half the demand explains the entire drop. Try `latency.json` to see a pause, `unknown.json` for a declaration alone and `critical-dispute.json` for a safety warning even with disputed billing.

These are alternative synthetic histories, each covering two three-day periods. Their demonstration approval is created at replay time. An operational approval must precede recorded implementation. Never reuse sample validation claims for actual data.

## Read the amounts

| USD, selected support work | Planned | Matched | Partial | Lower demand |
|---|---:|---:|---:|---:|
| Service | 797.44 | 797.44 | 898.08 | 600 |
| Setup | 100 | 100 | 100 | 0 |
| Cost | 897.44 | 897.44 | 998.08 | 600 |
| Cost above plan | — | 0 | 100.64 | Withheld |
| Old service for this workload | 1,200 | 1,200 | 1,200 | 600 |
| Net saving, expected or estimated | 302.56 | 302.56 | 201.92 | Unknown |

Whole-workspace totals require every later service charge to match the independent record, the same set of rows and identities, complete coverage and a balanced statement. For 51% adoption the six other records add $6,740 to $998.08. The resulting $7,738.08 exceeds the saved budget by **$98.08**. The $100.64 above plan answers a different question.

All amounts use integer millionths of USD. Per-success ratios round to the nearest millionth, ties to even, and are unavailable at zero successes. Keep the original costs and counts for recalculation. The comparison JSON includes scale, dates and numbered records. The owner note and print view omit private labels. Attach context privately before sharing. No note is sent.

### Accounting order

1. Freeze the archived selection including any manual percentage, policy, source, prior terms, original budget and reserve. The first expectation subtracts planned service and setup from the original no-change charge.
2. Count each unique invoice line once. Add service, setup, signed credits and adjustments. The statement check reconciles service separately. Exact duplicate IDs count once. Conflicts fail. A missing charge is different from a zero line. Actual less planned is positive for an overrun.
3. For a comparable linked change, reprice the old service and then the measured share and activation delay. Replace modeled returns with measured returns. Keep any residual between service and that settlement explicit. Add the setup difference, then credits and adjustments. The signed components must sum exactly to cost variance. A price or workload change with insufficient evidence remains unexplained. When the demand or outcome count changes, show the volume-only old-price reference where possible and withhold the ordinary variance and causal inference.
4. Where checks support an estimate, subtract reconciled service and invoiced setup from the same-work reference. Exclude unrelated credits and adjustments. Keep expected less estimated saving separate from billed less planned cost. Failed quality, unconfirmed terms and unexplained service differences block attribution. An observation cannot authenticate a deployment or prove causation. Verified savings always stay null.
5. For the next period reprice continuing versus every permitted higher whole percentage on the same workload. Sunk fees and activation delays drop out. Add a new setup fee once, even under stress. Slower adoption floors three quarters of the additional share. Keep allowances, minimums, tiers, overlap, return rounding, limits and protected traffic in the underlying price engine.

At 68%, the next workspace bill is $7,537.44. At 74% it is $7,501.92. At 75% it is $7,496. Slow adoption at 73% yields $7,507.84. The explicit savings objective ranks the best permitted incremental net result. An unattainable target stays unattainable.

## Bring a subsequent invoice

Use the [follow-1 JSON contract](follow.md) to check charges alone. For added evidence set schema to `follow-2`, keep every other field including `implemented`, and add the following two fields. **How do I add rollout evidence?** provides a private template in the saved comparison. It intentionally has empty fields. Use `cases/match.json` for a fully populated example. A PDF or arbitrary vendor export is unsupported.

- `receipt` is the 64-character lowercase SHA-256 digest of the matching local simulation. A file cannot create an approval. Open the exact original baseline on the same installation. The archive uses the most recent matching approval for that source or the selected trial. A different receipt cannot replace its expectation.
- `observations` is an array of at most 256 distinct selected rows. Use an empty list if all you have is a declaration. Supply each measured row once. Match the declared action and deployment reference in `implemented`. Keep the original model as the anchor on the usage row. The observation describes the split.

| Observation fields | Meaning |
|---|---|
| row, action, baseline, candidate | Original row ID, route / clean / both, exact original and proposed model. Use an empty candidate for cleanup alone. |
| started, active | First included activation date in UTC, within the later window. Boolean indicating continued operation. An ended rollout receives historical review. |
| eligible, percent, switched, skipped, returns, protectedTouched | Counts and achieved integer share, with switches before returns and removed duplicates separate. Count original calls before suppression. Match measured exposure and contract rounding. |
| lostTasks | Count of distinct tasks lost among suppressed requests. Use null for unknown or inapplicable. Cleanup requires the original duplicate attestation and an audit. |
| termsConfirmed, remainingCovered, extraFee | Booleans confirming unchanged pricing and coverage including permissions, capacity and representativeness of the remaining cohort. New setup cost in integer millionths, or null when unknown. |
| evaluation | A distinct [strict paired evaluation](rollout-advice.md) with its own dataset, IDs, test date, context and validation declarations. Use null if unavailable. Include fresh cases, latency including returns and any lost critical cases. No prompts, customer identifiers or free text. |

The service periods must be adjacent and equal in duration or both complete calendar months. Use increasing revisions and nondecreasing recording time. Include explicit setup even when zero. The independent-contract model cannot apportion shared billing pools across owners. Signed offsets never repair disputed service rows. The workspace bill needs separate coverage beyond the selected intervention.

## How advice is chosen

A link requires the original decision, identity, matching declaration and measured observation. A current serious safety signal takes precedence over disagreement about price. An expired, superseded, paused or ended change receives historical review even if a critical warning remains. Each workflow keeps its own finding. In mixed portfolios, one workflow cannot justify expanding or undoing the rest.

| Result | Reason and next check |
|---|---|
| Review evidence | Missing link, stale authority or uncertain scope. Check the exact receipt and implementation before acting. |
| Recommend rollback | Linked active critical regression, protected calls touched or distinct tasks suppressed. Review the affected scope and safe prior state with the owner. |
| Pause expansion | Evidence conflicts, exposure misses plan, quality is uncertain or deteriorates, or costs need investigation. Freeze further rollout and requalify. Existing traffic is unchanged. |
| Hold | Continuing meets the goal or a larger permitted share cannot satisfy it or improve the selected objective. Monitor the next period. |
| Expand | One current reconciled change with qualified coverage can improve the objective. Inspect the adjacent choice and downside and seek fresh approval before moving traffic. |

The strict paired test tracks losses and gains separately. With zero losses, the one-sided 95% upper limit is `1 − 0.05^(1/n)` for n previously passing independent representative trials under common risk. At least 299 prior passes are needed for the 1% bound. This alone is insufficient. Model, workflow, sampling declarations, return frequency, latency, critical flags and sample freshness also matter. Reused datasets and IDs are checked across rows. Renamed or selectively sampled evidence cannot always be detected.

## Trust and retention

The original [simulation history](archived.md) stays read-only. This screen never routes traffic. For browser uploads the server keeps one checked preview per import, binds its single-use reference to the receipt, state and day, and rejects older accepted revisions within that import. Dismissal revokes the preview. Fictional alternative cases may reuse a revision. Changing the goal or reopening a comparison can resend the invoice to the loopback server for validation. Configured-file mode rechecks the file on acceptance. These ordering checks do not create a durable invoice ledger across tabs, restarts or independent imports. Always use the latest corrected statement. Reloading requires choosing the files again.

See [contributor checks](../CONTRIBUTING.md). The server, browser and examples run locally with synthetic data. No provider connection, policy enforcement, persistent invoice storage or automatic savings recognition is implied.
