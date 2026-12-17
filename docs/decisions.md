# Spending decisions · local guide

Use Python 3.10+ from the repository root. Start `python3 dashboard.py --demo` and open [June spending](http://127.0.0.1:8765/june). The default [April credits](http://127.0.0.1:8765/) route still uses the original credit engine. Set a different port with `--port 8766` and change your URL accordingly. The June endpoint is available only with the demo flag. It runs without credentials or internet access.

## Two-minute walkthrough

1. Choose June and June 20. For a clean run use Demo settings → Restart replay. The top of the page shows the UTC cutoff. The coverage count includes both matched months. Use the linked spend increase to compare the cost of a successful outcome and investigate the June 20 retrieval increase. Go back to Overview.
2. Select Find a plan. Inspect the failed Lite evaluation and the $30/day overlap. Choose best fit. Pin A, move the slider one day and compare. Restore A. Test demand scenarios to compare the last feasible date at different volumes.
3. Save the June 21 plan. Assign a decision owner and review day. On Plans, mark the draft accepted and record a reason. Try Owners to split platform charges or preview individual thresholds. Changes stay local.
4. Move the stage to June 27. The replay always reveals the same history, regardless of your decision. Mark the plan in review, inspect the customer replies variance and print the finance brief. Check Engineering and Owner before exporting Markdown.
5. Move to June 30, then Invoice received. Compare the monthly service total against the net invoice. Try Exceptions and Conflict. Go back to an earlier stage to inspect past evidence in read-only mode. A restart creates a new run, retaining previous records in SQLite. There is no in-app restore for archived runs.

## Source contract

All data here is fictional. The vendor names identify the two existing cost-file adapters used at reconciliation. The model names, rates, evaluation results, owner mapping, duplicate attestations and support outcomes are local examples. No raw request logs, prompts, credentials or external calls are involved. The normalized importer only accepts Northstar-shaped synthetic June 20 snapshots. It intentionally has no subsequent observations or invoice.

Download the JSON example through Demo settings → Import scenario. The versioned schema is `northstar-1`. Use exactly the fields below. To generate the same file from the repo use the following command.

```sh
python3 -c 'from decisions.fixtures import fixture; import json; print(json.dumps(fixture(), indent=2))'
```

| Field | Meaning and constraints |
| --- | --- |
| schema, currency, budget | northstar-1, USD, positive integer cents up to 100,000,000 |
| days | 40 rows in order, May 1–20 then June 1–20, 2025 |
| date | UTC service day YYYY-MM-DD |
| calls | Seven integers from 0 to 100,000 in the order below |
| rates | Seven integers from 1 to 1,000 cents per call effective that day |
| successes | One daily count of distinct successful outcomes, 0 to 100,000,000 |

The seven positions are batch (eligible triage), repeat (eligible duplicate triage), echo (duplicate indexing), answer (protected replies), retry (required retries), shared (platform retrieval), unknown (unassigned). Each value represents a disjoint cohort. Changing a count inherits the synthetic cohort's evidence and rates apply independently each day. The model and cents identify the rate version. Any real deployment must independently establish these classifications, rate applicability and the distinct outcome denominator. The importer performs structural checks and a full-file preview, without independent verification of these attestations.

The UI caps files at 250 KB. Only confirmation stores a valid snapshot. Its canonical content hash selects a separate run history. Reimporting identical content reopens that history. Cancel has no storage effect. Use the template to access the same imported run again. Each evidence export is JSON, with monetary amounts in cents, source IDs, synthetic annotation fields and the original filtered rows. Split amounts are subsidiary allocations, never additional spend.

## State and recovery

Session storage remembers the selected demo and stage in the tab. The database at `private/forecast/northstar.sqlite3` stores replay runs, versioned allocations, simulated alert history, saved decisions and synthetic imports. It is unencrypted. Use a trusted single-user machine. Never expose the server through a tunnel. Preview filters are not access controls. There is no sending, enforcement or provider configuration. Acknowledgement in the April queue is separate from June's threshold history. June stores one alert per applicable scope, owner and amount per run. Rules apply to the observed month to date. Rule edits do not delete historical alerts. The two departments have separate personal overrides. Service keys require explicit limits. Shared allocations never count again toward a personal limit.

Writes are transactional and compare the current revision. A second tab that sees a different run or revision withdraws the report on focus or during a 30-second check while visible. Reload to see the saved state. Selecting a bad statement preserves the displayed previous result. The Stale and Incomplete examples demonstrate paused analytics. Restore June data selects the complete base replay. The Corrected case is a separate repeatable fixture with a June 18 unassigned adjustment. It leaves the independent invoice unchanged.

No migration of previous data is needed. Back up private files securely before upgrading. To roll back, stop the foreground demo with Ctrl+C and use the earlier revision 67d7862 in a separate clean checkout. It ignores the new database. Reopening this release in the same directory restores the current run. Keep private files and operational data out of Git.

## Audit the math

- **Windows.** Compare completed June days against May 1 through the same day number. Cost includes retries and failures. Divide total spend by total distinct successful outcomes once per period. Empty denominators or incomplete coverage suppress unit metrics. Volume effect equals the change in successes times the old unit cost. The efficiency effect is the residual change. For June 1–20, $5,600 becomes $9,600. Volume explains +$5,600 and unit cost explains −$1,600. The pivot decomposes the same net change. Never add the two views. Daily cohort spikes separately require seven earlier days, a positive median, at least $25 excess and at least 50% relative excess. There is no causal inference.
- **Forecast.** Start from observed service costs through the cutoff. Scale the last seven days' average call mix by 50–150% assumed demand. Reprice this basket at its recorded effective rates. Future days use that same expected mixture. Round the aggregate daily pace to integer cents, ties to even. Assign residual cents to cohorts by largest fractional remainder in stable order. Unchanged spend equals actuals plus days left times pace. Equality with the budget consumes it. Crossing requires strictly more. Affordable daily spend floors the remaining budget divided by remaining days to cents, with zero as the minimum.
- **Eligibility.** Both action types begin no earlier than June 21 and share a chosen activation day. First remove only attested duplicates, at most 2,000/day. Apply the chosen rollout independently to qualified surviving calls, at most 4,000/day. Caps apply pro rata to the projected daily mix. No protected traffic or required retry is eligible. Only one cheaper route can be selected. In the standard case, 1,500 × $0.08 plus (3,000 − 600) × $0.05 gives $240/day. Fixed fees enter once on activation, with zero fees in the demo. Estimated avoidance equals unchanged spend less modeled spend. Delay compares moving the same decisions one day, including losing the intervention entirely on the final day.
- **Search.** Enumerate no action, duplication suppression, either route, and suppression plus either route. Compare the same 40 synthetic triage inputs and evaluator. Require full pairing, at least 95% passed, no critical failures and p95 at most 450 ms using nearest rank. Lite fails. Among eligible plans minimize nonnegative gap first, then count of changes, then ordinal burden (one for duplicate suppression, two for routing), residual spend and stable identifiers. Latest start applies to that combination. No optimality beyond this finite action set is implied. Scenario demand inputs carry no probabilities. Source costs and recorded outcomes stay fixed.
- **Responsibility.** Fixed weights represent shares of their sum, and measured weights use direct calls by department and day. Round Product to nearest cent, ties to even. Service receives the remainder. Zero combined weights leave shared costs unsplit. Unmapped costs stay unassigned. Plans preserve their price path, decision owner, budget, start, review and action assumptions. Transitions append dated reasons. Revisions are separate decisions.
- **Close.** At June 27 the recorded service total is $11,385 against $11,280 planned. Customer replies cost $15 more per day for seven days. A $255 pace gives $12,150 at close. Independent fictional OpenAI API and Gemini invoice lines total $12,150. A $30 credit changes payment to $12,120. The $2,250 difference from the original projection is an observed difference only. No reviewed causal savings are claimed. See [evidence requirements](operations.md#financial-records) for the existing ledger. The invoice variants exercise unmatched charges, ignored identical duplicates and rejected conflicting IDs.

## Product references

The following public references informed interaction choices. The app runs independently of these services.

| Reference | Local use |
| --- | --- |
| [Ramp overview](https://ramp.com/ai-cost-monitoring), [spikes](https://support.ramp.com/ai-spend-spikes/), [soft limits](https://support.ramp.com/ai-spend-limits/) | Owner investigations, scoped thresholds and local previews |
| [CloudZero](https://docs.cloudzero.com/docs/unit-economics) | Successful outcomes as a denominator for total cost |
| [Finout](https://docs.finout.io/user-guide/inform/shared-cost-reallocation/how-to-use-shared-cost-reallocation) | Preview fixed and usage-weighted allocations |
| [Langfuse](https://langfuse.com/docs/evaluation/experiments/compare-experiments) | Paired case review with cost and latency trade-offs |

## Reproduce the checks

Run `python3 -m unittest discover -s tests -v`. Use an isolated copy for optional browser tests because they create fictional records and restart demo runs. With Playwright and Chromium available and the local demo running on the default port, run `node tests/browser.cjs` then `node tests/decisions.cjs`. The June test accepts DEMO_PORT. Set CHROMIUM to a custom browser binary, SHOTS to an existing screenshot directory and AXE to a local axe.min.js for automated June accessibility checks. Without AXE those checks are skipped. Real hardware, screen readers, multiple browser engines and live API integrations require separate verification.
