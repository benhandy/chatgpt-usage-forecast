# ChatGPT Usage Forecast

[![Tests](https://github.com/benhandy/chatgpt-usage-forecast/actions/workflows/tests.yml/badge.svg)](https://github.com/benhandy/chatgpt-usage-forecast/actions/workflows/tests.yml)

**See when your team is on pace to exceed its ChatGPT credit allowance, what the overage could cost, and what daily pace would keep you within budget.**

**Why I built it:** Our organization lacked proactive visibility into rising ChatGPT credit usage, and the delay in spotting potential overages proved costly. That experience motivated me to build a forecast that shows when the current pace could exceed the allowance while there is still time to adjust.

Built for admins of credit-based ChatGPT Enterprise workspaces. Give the tool your billing cycle, included credits, overage price, and daily usage. Explore a local dashboard or generate a Markdown or JSON report with an optional exit signal for a private scheduler. Python 3.10+ and its standard library are all you need. GitHub Actions runs the test suite on Python 3.10 through 3.15 for each push and pull request.

## Open the local dashboard

From the repository root, run the following command with Python 3.10 or later.

```sh
python3 dashboard.py --demo
```

Open [the dashboard on this computer](http://127.0.0.1:8765/). On Windows use `py -3` in place of `python3`. The demo uses fictional data, local assets and the Python standard library. No credentials or external network access are needed. Use `--port 8766` if the default port is busy. Press Ctrl+C in the terminal to stop the server.

### Try a complete month of AI spending decisions

Open [June spending](http://127.0.0.1:8765/june) from the demo. Explore a fictional metered USD budget, compare quality-qualified changes and save a decision. Advance one week to inspect drift and then reconcile the independent invoice. April credits and June metered spending use different units and remain separate.

See [the walkthrough and import contract](docs/decisions.md) for an offline demonstration and replay controls.

## Stress lab

Open [Stress lab](http://127.0.0.1:8765/lab) from either local demo. Explore a fictional year, make a blind decision and inspect the cost of waiting. Run `python3 stress.py full` once to populate the 20-seed study. See [the experiment guide](docs/stress.md) for reproduction, commercial assumptions and limitations.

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
