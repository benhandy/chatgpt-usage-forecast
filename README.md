# yawn.spend

**AI Spend Intelligence** · [![Tests](https://github.com/benhandy/yawn.spend/actions/workflows/tests.yml/badge.svg)](https://github.com/benhandy/yawn.spend/actions/workflows/tests.yml) · [MIT](LICENSE) · Python 3.10+

**What’s driving your AI bill?** See where the money went in one spreadsheet. Add an earlier export to trace the change to providers and dates. With contract and quality evidence, test what would change the bill after setup and see where a slower rollout would leave you.

[![yawn.spend Home with a trail of three-circle marks passing behind an engraved glass case.](docs/home.png)](docs/vitrine.md)

Run locally with Python 3.10+ and the standard library.

```sh
git clone https://github.com/benhandy/yawn.spend.git
cd yawn.spend
python3 dashboard.py --demo
```

Open [Home](http://127.0.0.1:8765/home) and choose **Start an analysis**. [Workspace](http://127.0.0.1:8765/workspace) opens empty. Enter one total or try the [sample charge CSV](web/inbox/charges.csv). Choose **Compare with a budget** and enter `250`. You should see **$2.25 under budget**. Select the number to [check the arithmetic](docs/workspace.md#check-the-sample-bill). The local Python server checks your input. Use de-identified data. [Formats, limits, retention and recovery](docs/workspace.md).

**Finance** · In Workspace, choose **Use an agent → Run local example**. Two fictional teams share one allowance. See what changed, compare the pace needed to avoid overage and check the arithmetic under **How we read this**. Switch to the linked bill or the conflicting invoice. You can still choose files or enter a total directly.

**Agent developers** · Run `python3 -m connected demo` on macOS or Linux. A separate local client discovers and calls three read-only tools over stdio. [Register a source or send an export](docs/connected-review.md) · [Protocol and client setup](docs/agent-protocol.md). The example requires no credentials, inference or network. Live hosts and provider accounts are unverified.

**Two invoices in one export.** [Choose a bill](examples/imports/linked.csv) in Workspace. Check the first invoice’s $1 discount, then select Undo to inspect the second account. [How the reader verifies the numbers](docs/itemized.md).

**One invoice across three sheets.** [Try the two-department workbook](examples/imports/departments.xlsx). See why $200 in new charges leaves $215 due, then inspect the checks behind both numbers. [Read the engineering report and reproduce three synthetic studies](docs/reconciliation.md).

**Why is the amount due higher than this month’s spend?** Open the [fictional workbook](examples/imports/carryover.xlsx) in Workspace. Four charge lines add up to $7,110. An unpaid $340 brings the amount due to $7,450. [Check the two calculations](docs/ordinary.md#read-a-statement) or [inspect the independent synthetic benchmark](docs/billing-benchmark.md).

**Have a spreadsheet already?** [Bring ordinary exports](docs/ordinary.md). Drop an itemized Excel or CSV bill into Workspace. Check the printed total, try a different cost column, then add deployment and routing records. [Walk through a fictional approval and five ordinary files](docs/operational.md) to compare the next invoice and test a new budget.

**Did the rollout work?** [Check the next invoice](docs/outcomes.md). The same $897.44 bill can mean hold steady or review a rollback. See how one new critical failure changes the answer, then test the smallest increase that fits next period’s budget.

**How many calls should move?** [Try a recommendation that changes with your budget](docs/rollout-advice.md). In a fictional support workflow, moving 68% of eligible calls meets a $7,640 budget. If only three quarters of the rollout happens, plan for 91%. See the next smaller choice, inspect quality checks and review an exact local simulation.

**Which work is worth changing?** [Try the two-minute workflow review](docs/workflow-review.md). A fictional switch can reduce a bill by $492 at full adoption while a 10% pilot costs $40.80 extra. Change the scope, inspect paired failures and see why a supported cleanup can survive a blocked downgrade.

**Who drove the increase?** North has the largest bill. South rose $100 while two other providers fell $20 combined. [Try the two-week example](docs/workspace.md#which-provider-changed-the-bill) to check the dates behind the $80 increase, then see why three missing days change the budget decision.

**Why might a switch cost more?** In the [fictional example](http://127.0.0.1:8765/demo#allowance), both models fit the allowance. The service bill stays flat and setup costs extra. A total or ordinary spreadsheet alone cannot establish this.

<details>
<summary>Investigate the full fictional bill and review one change</summary>

Open [Overview](http://127.0.0.1:8765/demo) and choose **Play comparison**. Or hover, focus or tap **75% of planned rollout**. Harbor’s estimate moves from $12 under target to $181 over. The recorded bill stays fixed. Choose **As planned** to return or **Start walkthrough** for a guided tour. All decisions stay on this machine. No provider keys or paid calls. Stop with Ctrl+C. On Windows, use `py -3`. To change ports, add `--port 8766` and use the printed address.

![Harbor’s closed bill is $640 over budget. Two proposed changes leave $12 in the budget and miss by $181 with slower rollout.](docs/opportunities.png)

<details>
<summary>Watch the bill change in six seconds</summary>

![Local browser recording. Support contributes $148 less and invoice cleanup $45 less. The estimate rises by $193.](docs/interactive-bill.gif)

</details>

### Decide whether to spend another $20

1. **Read the gap.** Harbor spent $7,940 against $7,300. Two workflow changes could reduce a repeat bill by $652 after $120 of setup. At 75% of planned rollout the reduction falls to $459. Open **Check the math**. Support saves $148 less and invoice cleanup saves $45 less.
2. **Compare plans.** Add Daily digest deduplication. An extra $20 of setup for a third workflow buys $124 more estimated reduction, leaving $136. At slower rollout this still misses by $93. Even the best result in that test misses by $54.28.
3. **Rehearse the decision.** Return to **Fewest changes** for this two-workflow example. Choose **Review both changes**, then **Approve simulation**. Check the extraction rule would skip 1,500 duplicates without switching models. Download or roll back the receipt. No real limits change.
4. **Check the next bill.** The two selected workflows cost $1,920 against $1,268 planned. Try **Lower demand** to see how a bill could fall without a successful intervention. Use **Brief & export** to take the decision to finance.

<details>
<summary>See the slower rollout, alternatives and follow-up invoice</summary>

![The slower estimate is $7,481 while the closed bill stays $7,940.](docs/rollout.png)

![Four distinct plans with the cost of the next change and its rollout risk](docs/compare.png)

![The same-demand invoice and its separate whole-workspace reference](docs/invoice.png)
</details>

**A good reason to leave the largest consumer alone.** Choose **Why leave the $3,200 expense alone?** or open Research synthesis in [Explore](http://127.0.0.1:8765/inbox#usage). Both models fit in its allowance. Switching would leave $3,200 in service charges and cost $140 in setup.

[Design and accessibility](docs/clarity.md) · [Recover a rejected file](docs/import-feedback.md) · [Reproduce all 16 choices](docs/portfolio.md) · [Check atomic approval](docs/approval.md) · [Try two local files](docs/follow.md) · [Compare a past approval](docs/archived.md) · [Trace each screen and CLI](docs/workspace.md)

Select **Review both changes** and review the extraction change alone. Compare it with the separately priced alternative. Approving a single change requires its own confirmation. Find the receipt on that workflow to pause or roll it back.

</details>

### Where the forecast broke

In the original simulation, **279 of 847** requests projected to fit the budget later missed it. We froze a [test protocol](docs/risk.md) and compared six strategies on 20 fresh annual seeds. The [experimental challenger](http://127.0.0.1:8765/inbox#study) cut modeled exposure by $195,179.79 across 1,440 months. False early warnings rose from 146 to 333, fees rose by $42,160 and the worst monthly overrun stayed the same. The incumbent is still the default. [See the losses and reproduce the experiment](docs/risk-results.md).

| Start here | What you can verify |
|---|---|
| [Operator walkthrough](docs/opportunities.md) · [Input formats](docs/evidence.md) | Import metadata, keep provider products separate, verify costs and see what blocks a recommendation |
| [Shadow gateway](docs/shadow.md) · [Owner reviews](docs/review.md) | Inspect local decisions, budget reservations, race handling and comparable follow-up periods |
| [Engineering guide](CONTRIBUTING.md) · [Offline CI](https://github.com/benhandy/yawn.spend/actions/workflows/offline.yml) | Follow the data flow, run independent pricing checks and reproduce the browser tests |

Use `python3 -m opportunities` to print the standalone workflow analysis. Use `python3 -m unittest discover -s tests` for the standard-library suite. With the [verification tools installed](CONTRIBUTING.md#reproduce-the-release-checks), run `bash scripts/verify.sh` to test a clean archive.

### What would waiting three days cost?


![A simulated Orchard Commerce month. The two-action plan costs $48,074.64. Waiting three days adds $2,003.28.](docs/waiting.png)

In this fictional December, acting immediately reduced the simulated all-in cost by $13,300.42. The final bill plus setup still exceeded budget by **$16,574.64**. [Replay the decision](http://127.0.0.1:8765/lab#case?seed=73120&company=2&month=12) and choose **3d** to reproduce the comparison above.

## Choose a starting point

| I want to… | Open in the local demo | Data I can use |
|---|---|---|
| Forecast a ChatGPT credit overage and find the latest day to intervene | [April planner](http://127.0.0.1:8765/) | Fictional example or [your own credit totals](#use-your-own-data-privately) in a separate run |
| Compare lower-cost models, review quality limits, assign an owner and reconcile a bill | [June spending](http://127.0.0.1:8765/june) | Fictional replay or [a constrained June scenario](docs/decisions.md) |
| Test a decision before seeing the outcome | [Stress lab](http://127.0.0.1:8765/lab) | Six simulated companies and 12 months per seed |

Use on a trusted, single-user machine. The server has no sign-in. It cannot enforce provider limits or change a user's model. The optional ChatGPT adapter reads workspace totals and has been tested against fixtures only. The [operating guide](docs/operations.md) explains supported billing files, local storage and evidence requirements.

## Stress lab

Run the following from the repository root to populate [Study](http://127.0.0.1:8765/lab#study), check the recorded bills against a separate pricing implementation, and reproduce a decision where reducing usage **increased** cost.

```sh
python3 stress.py full
python3 verify_stress.py
python3 stress.py case 73106 1 2
```

In February, Fieldwork Studio already had enough included credits. Switching models reduced usage by 25,210 units. The invoice stayed at $3,200 and the switch added $140. [Inspect this case](http://127.0.0.1:8765/lab#case?seed=73106&company=1&month=2).

The frozen benchmark spans 1,440 synthetic company-months. The optimizer cost more than doing nothing in 17 of 1,415 comparable decisions. Another 25 lacked eligible evidence. These results describe this simulator only. Read the [methodology and limits](docs/stress.md) or inspect the [year matrix](docs/year.png).

### How the experiment works

1. [Generate demand and incidents](lab/world.py) independently of each policy.
2. [Freeze the evidence](lab/evidence.py) at the decision date. Later corrections and unannounced changes stay hidden.
3. [Rank eligible actions](lab/policy.py) using expected exposure, implementation burden and price.
4. [Settle realized usage](lab/settlement.py) against the contract, then [score forecasts and decisions](lab/scoring.py) separately.

## Open the local dashboard

Use the April example to compare forecasts that disagree about the risk of an overage.

![April demo showing an April 19 action deadline, an April 27 projected overage and two possible daily targets](docs/dashboard.png)

### A 60-second walkthrough

1. **Read the conflict.** On the morning of April 15, the cycle average of 400 credits/day predicts no overage. The latest seven days average 520/day and project $115.20. Select another baseline to compare. The original CLI signal still considers all four scenarios under **Show math & assumptions**.
2. **Choose a start.** A target of 400/day starting April 15 fits exactly. Select **Try latest start**. If essential work needs at least 360/day, April 19 is the last feasible date. Four days at 520 and twelve at 360 consume the remaining 6,400 credits. The first day above allowance at unchanged pace is April 27.
3. **Test delay.** Focus the date slider and press Right once. Starting April 20 at 360/day leaves $9.60 in projected overage. Move to April 22 and the safe maximum falls to 306.66/day, below the minimum. The waiting table holds the selected target constant. Its safe column separately computes the maximum affordable pace for each date.
4. **Check the evidence.** Pin plan A, adjust the target, compare plans and choose one to assign a review date. Open **Usage** for the two completed weeks, including team offsets and unallocated usage. Open **Daily values** on Overview for exact cumulative totals. Reset and open **Weekly brief** to copy or download a recommendation. The app sends nothing.
5. **Check the outcome.** With the reset plan, choose **Save plan**, then **Plans** → **Load plan JSON** and replay the loaded plan a week later. You can also try the current plan directly. The second fictional snapshot is 150 credits above plan through April 21. The revised safe pace is 383.33/day. The **Backtest** tab uses a separate completed fictional cycle.
6. **Review the exceptions.** In **Usage**, expand April 14 to see the contribution by department. Open **Owners** to preview the Engineering review and try its local actions. In **Invoices** find an $8 mismatch, an unmatched $3.50 line and a duplicate. The example has insufficient evidence to verify savings.

### Use your own data privately

Use the same plan and source formats as the CLI below. The dashboard accepts an optional separate team file and an exclusive UTC cutoff.

```sh
python3 dashboard.py --csv private/daily-credits.csv --plan private/plan.json
python3 dashboard.py --csv private/daily-credits.csv --plan private/plan.json --teams private/teams.csv
python3 dashboard.py --api --plan private/plan.json
python3 dashboard.py --csv examples/daily-credits.csv --plan examples/plan.json --as-of 2025-04-15
```

- **Snapshot.** Launch reads one workspace. Use the refresh button to re-read the source and reset the simulation. Reloading the browser alone reads the server's existing snapshot. If a refresh fails, resolve the error and retry. Check the through-date each time. Use the day after cycle end as the cutoff to backtest a complete CSV longer than the recent window.
- **Minimum pace.** This is the lowest daily target your operations can sustain. It starts blank outside demo mode. Enter nonnegative rates with up to two decimal places. When raising the minimum above the current target, raise the target too. The deadline assumes the selected baseline continues until the first day at the minimum. The calendar uses whole UTC days. A partial day never counts as complete. A delay can decrease overage when the proposed target is higher than the baseline.
- **Team detail.** Use exactly `date,team,credits` as in [the sample](examples/teams.csv). Supply one non-overlapping row per case-sensitive team name and UTC date. Duplicates and amounts exceeding that day's total fail validation. Missing coverage is labeled **Unallocated**, a reserved name. Totals remain authoritative. Coverage is the share of credits assigned across the two windows. Changing coverage can mimic a change in activity. Team rows cannot establish causation or a team's share of a pooled bill.
- **Follow-up.** The downloaded JSON includes original usage history, dates, assumptions, baseline and dated targets. Reopen it against a refreshed source to compare newly completed days. Terms and historical totals must match. Use only snapshots from the same workspace. The app checks consistency, but cannot authenticate a file or distinguish two workspaces with identical history and terms. The revised finish assumes the original targets for the remaining days. Differences are estimates, never proof of savings.
- **Data handling.** Use a trusted personal machine. The server binds only to 127.0.0.1 and has no user authentication. Other local processes may access it. Never expose it through a tunnel or public proxy. Files, downloads, copied briefs and screenshots may reveal sensitive billing information. Store them privately. The read-only API is the only mode that contacts a provider. It has been tested with simulated responses only.

### Scheduled refresh, owners and invoices

Read the [operating and migration guide](docs/operations.md) for local sync, optional foreground scheduling, dated department budgets, anomaly thresholds, weekly Markdown briefs, provider schemas, evidence requirements, failure recovery and rollback. The dashboard writes private SQLite state below `private/forecast/`. Scheduled refresh is opt-in. The outbox only previews messages locally.

ChatGPT workspace API access has been checked against documentation and mocked responses. The four additional provider adapters read local files. They have been tested on synthetic data only.

## Design choices

**Why I built it.** Our organization lacked proactive visibility into rising ChatGPT credit usage, and the delay in spotting potential overages proved costly. That experience motivated me to build a forecast that shows when the current pace could exceed the allowance while there is still time to adjust.

- Uses Python's standard library so the forecast runs without a service or third-party packages; `Decimal` and exact fractions keep calculations stable until display formatting.
- Keeps CSV and read-only API ingestion separate from the shared forecast logic, with complete-day validation so missing data cannot quietly become zero usage.
- Reports several pace scenarios and explicit assumptions rather than presenting a single estimate as a probability. Markdown is human-readable by default, with versioned JSON for automation.

## Run the demo

Download or clone this repository, open a terminal in its root, and run the bundled fictional example. The demo runs offline.

```sh
python forecast.py --demo
```

On Windows you can use `py -3` in place of `python`. On macOS or Linux you can use `python3`.

The fictional team has used **46.7%** of its credits. Overage to date is **$0**. The cycle average looks sustainable, but the last week tells a different story.

| Fictional April scenario | Credits per day | Cycle-end credits | Estimated total overage | First day above allowance |
| --- | ---: | ---: | ---: | --- |
| Cycle average holds | 400 | 12,000 | $0.00 | None this cycle |
| Lower recent pace (P25) | 490 | 13,440 | $86.40 | April 28 |
| Typical recent pace (mean) | 520 | 13,920 | $115.20 | April 27 |
| Higher recent pace (P75) | 555 | 14,480 | $148.80 | April 26 |

The team has 6,400 credits for the remaining 16 days. An average of **400 credits/day** fits that balance. That gives an admin a specific choice to discuss while there is still time to adjust. [Full demo output](examples/forecast.md)

## Reuse the report as JSON

Add `--format json` to a demo, CSV, or API forecast command to write one JSON object to standard output. Markdown remains the default. Errors still go to standard error, and `--check` keeps the same exit codes.

```sh
python forecast.py --demo --format json
python forecast.py --csv private/daily-credits.csv --plan private/plan.json --format json
```

The versioned object contains `signal`, `source`, cycle dates and coverage, current credit position, and the pace scenarios. Numeric values are rounded to the same display precision as the Markdown report; dates use YYYY-MM-DD. A scenario's `first_projected_overage_date` is `null` when it has no projected crossing date. The output explicitly indicates that scenario probabilities are not included.

OpenAI supports configurable credit-threshold alerts and overage limits on eligible workspaces. This template adds a forecast based on how quickly the team is using credits, including a warning when the recent trajectory points to an overage. It runs as a reporting tool. Workspace controls and billing stay with the administrator. [OpenAI guide to usage limits and overages](https://help.openai.com/en/articles/20001001)

## Use it with your own workspace

### 1. Set the billing assumptions

Create a local folder named `private`. Copy `examples/plan.json` to `private/plan.json` and replace the fictional settings. The folder is ignored by Git.

| Setting | What to enter |
| --- | --- |
| `cycle_start`, `cycle_end` | First and last dates of the cycle, both inclusive, in YYYY-MM-DD format. Confirm they align with your source's UTC daily buckets. |
| `included_credits` | Total spendable credit allowance for the entire cycle, including credits already used. Using the current remaining balance here double-counts consumption. |
| `overage_price_usd_per_credit` | Your agreed USD price for each excess credit. The example price is fictional. |
| `recent_days` | Number of completed days for the recent-pace scenario. Defaults to 7. |

Use one workspace and a cycle with a known allowance and a single marginal USD rate. Update the plan for each new cycle and reconcile any credit grants or adjustments. Contracts with changing rates, expiring or tiered credits, native USD pricing, or a credit pool spanning a different period require a different billing model. A hard spending cap can change actual future usage.

### 2. Choose a usage source

**CSV.** An authorized admin can download usage detail from workspace Billing where available. In a local spreadsheet, select one workspace and the matching cycle, use workspace-wide daily credit totals, and save just the two columns below as `private/daily-credits.csv`. Column names in raw exports may vary. If the export has line items, aggregate a single set of non-overlapping credit records by UTC date. Combining subtotals with totals double-counts usage. [OpenAI billing and usage report guidance](https://help.openai.com/en/articles/20001001)

```csv
date,credits
2025-04-01,250
2025-04-02,310
```

Supply a row for every completed day since cycle start. Enter a zero only when the source confirms zero usage. Message counts, token counts, and API Platform charges use different units.

```sh
python forecast.py --csv private/daily-credits.csv --plan private/plan.json
```

**Read-only API.** If your workspace has the unified Daily Usage Analytics API, set `CHATGPT_WORKSPACE_ID` and `CHATGPT_ADMIN_KEY` in the process environment using your local secret manager. Use a workspace-scoped ChatGPT Admin key with `enterprise.analytics.usage.read`. Launch the command in that environment. [OpenAI analytics access guide](https://learn.chatgpt.com/docs/enterprise/analytics-api)

```sh
python forecast.py --api --plan private/plan.json
```

The adapter requests workspace grouping, follows pagination, and reads the daily credit total. It discards breakdowns and keeps API responses in memory. A missing day, unavailable credit value, unexpected per-user row, incomplete page sequence, or nonzero native-USD usage stops report generation. Offline tests use mocked and synthetic responses to cover pagination, HTTP and transport failures, invalid JSON, and unexpected page or row formats. They do not contact OpenAI or confirm compatibility with a live workspace. Verify endpoint availability, permissions, eligibility, and response fields against the current [Public Admin API reference](https://chatgpt.com/public/admin/api-reference) before relying on API mode.

### 3. Read the warning

| Report signal | Meaning |
| --- | --- |
| PROJECTED OVERAGE | There are still credits available, but at least one scenario exceeds the allowance by cycle end. |
| AT ALLOWANCE | Completed-day usage exactly equals the allowance. |
| OVER ALLOWANCE | Completed-day usage already exceeds the allowance. |
| WITHIN ALLOWANCE | All pace scenarios finish at or below the allowance and credits are still available. |

**Forecast math.** For each scenario, projected credits equal credits used plus scenario pace times days remaining. The cycle-to-date pace is the mean of all completed days. The typical recent pace is the mean of the recent window; the lower and higher recent paces are the interpolated 25th and 75th percentiles of its daily credits. Estimated total overage equals the positive difference between projected credits and the allowance, multiplied by the contract rate. The first projected overage date is the first day cumulative credits would be **strictly above** the allowance. The remaining daily budget is unused credits divided by days left, rounded down to two decimals.

The lower, typical and higher rows are scenarios, not probabilities or confidence intervals. They assume each pace continues through cycle end and do not model day-of-week patterns or future changes in usage.

The default cutoff is the start of today in UTC. Today's incomplete usage is excluded. With fewer completed days than the recent window, all recent scenarios use the available history and may coincide. The scenarios assume their respective paces continue. They do not model future rollouts, holidays, usage caps, or reporting revisions. Use issued billing records for actual charges.

## Make it a recurring early warning

Run the API command daily on a private scheduler after the previous UTC day's usage is available. For CSV mode, refresh the CSV before each run. Both modes re-read the cycle to pick up revised daily totals. A report with stale or incomplete inputs must be treated as unavailable even if the previous run was healthy. Update the plan dates and terms at rollover. The CLI rejects expired plans and cycles without a completed day.

```sh
python forecast.py --api --plan private/plan.json --check
```

| Exit code | What your scheduler should do |
| --- | --- |
| 0 | Report completed. With `--check`, both projections fit and credit remains. |
| 3 | Route the Markdown report to your budget owner through your existing private notification channel. |
| 2 | Report unavailable. Surface the error, refresh the source or fix the plan, then retry. |

For Windows Task Scheduler, set **Program** to your Python executable, **Arguments** to the script and options above, and **Start in** to the repository folder. On other systems, use the same command with absolute paths in cron or your job runner. Wire exit codes 2 and 3 to your chosen notifier if you want a push alert. The Markdown report is written to standard output and errors are written to standard error. Keep live inputs, output, secrets and scheduler logs private.

## Reproduce and verify

Use the exclusive cutoff to replay a particular morning. The row for April 15 is present in the fictional CSV, so this command also demonstrates partial-day exclusion.

```sh
python forecast.py --csv examples/daily-credits.csv --plan examples/plan.json --as-of 2025-04-15
python -m unittest discover -s tests -v
```

The test suite covers the early warning, exact exhaustion, fractional credits, missing and duplicate days, incomplete pagination, and an already-over-budget closed cycle. All fixtures are fictional.

## Backtest a completed cycle

Replay each pace forecast after at least `recent_days` are complete, then compare its projected cycle-end credits with the actual cycle total. The input must contain one daily total for every day in a completed cycle. The report calculates mean absolute error across every replay. It scores early warnings only while completed usage is at or below the allowance, including the crossing day's replay before that day's usage is known. After a known overage, the forecasts still count toward error but cannot earn credit as early warnings.

```sh
python backtest.py --csv examples/backtest-daily-credits.csv --plan examples/plan.json
```

[Example backtest report](examples/backtest.md)

This separate fictional April cycle slows after a high-usage week, so the example can show the difference between a forecast and what eventually happened. The backtest evaluates the cycle average and all three recent-usage scenarios. Replay dates from the same cycle are related observations; this example demonstrates the calculation, not forecast accuracy. Assess a real model across multiple completed cycles.

## License

[MIT](LICENSE)
