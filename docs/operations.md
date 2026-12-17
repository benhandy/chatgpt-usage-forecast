# Operating Credit forecast

## One workspace per source

Run the dashboard from the same project directory each time. Keep credentials in the process environment. Store customer files and output outside version control. A private working directory on a trusted, single-user computer is required because loopback is not authentication. The browser can view local finance data including owner previews. Do not expose this service through a public proxy.

A complete offline replay with all optional inputs is available using the fictional fixtures.

```sh
python3 dashboard.py --csv examples/daily-credits.csv --plan examples/plan.json \
  --as-of 2025-04-15 --teams examples/teams.csv --budgets examples/budgets.json \
  --prior examples/prior.csv --ledger examples/statement.json --port 8766
```

Unlike demo mode, CSV replay starts with a blank sustainability minimum. Use one file path per workspace and data environment. Never reuse a workspace file path to load a different customer's data.

## Sync and recovery

```sh
python3 dashboard.py --demo --sync
python3 dashboard.py --api --plan private/plan.json --every 60 --dry-run
python3 dashboard.py --csv private/daily-credits.csv --plan private/plan.json --sync
```

- **One shot.** Add `--sync` to any dashboard source command. It exits after validation and an atomic snapshot, queue and brief update. A successful run prints coverage, corrections, last success and the weekly record key. Failure exits 2.
- **Schedule.** Add `--every 60` for hourly refresh in the foreground. Combine with `--sync` for a headless loop. Without `--sync` the web server refreshes its own source. Use one process per source. Preview with `--dry-run`, which makes no provider call and writes no state. Ctrl+C stops the process. No background service is installed. Finishing a sync starts the next interval. The local server can pause while it reads its source.
- **Health.** Click the source label next to Refresh. The browser checks freshness every 30 seconds and when it regains visibility. Stale data cannot produce a server brief. Idle views pick up successful automatic refreshes. If a version changes under a modified plan, refresh explicitly and reopen a saved plan. Save before changing sources. Failed reads retain the prior snapshot privately and mark it unavailable. Repair the displayed error and refresh. After an initial startup failure, fix the source and restart.
- **Storage.** SQLite files live in `private/forecast/`, separated by demo, historical replay and current mode, and by source identity and contract path. Every refresh reads the full completed portion of the cycle. A write lock and transaction prevent overlapping publication. Previous values are compared by date. Update the plan and all inputs at rollover. Expired plans fail closed. Changed terms invalidate saved plan comparisons. State is local and unencrypted.
- **API.** Configure the approved workspace ID and Admin key as described in the README. The dashboard retries transient transport errors and HTTP 429, 500, 502, 503 and 504 up to twice. It respects numeric Retry-After up to 15 seconds and surfaces longer or malformed values. Permission errors are final. The original forecast CLI still makes one attempt. Recheck billing eligibility and access against the [Analytics API guide](https://learn.chatgpt.com/docs/enterprise/analytics-api) and [Daily Usage reference](https://admin.openai.com/public/admin/api-reference#operation/get-analytics-workspaces-workspace-id-usage) before using a live account. The adapter reads workspace totals with inclusive start and exclusive end in UTC, follows cursors, and rejects missing days and mixed USD charges. Corrected source rows may change recent totals.

## Anomalies, reviews and weekly briefs

The last two complete seven-day windows are paired by weekday. A sustained change requires at least five pairs moving in the same direction and the overall mean moving that way. Each must meet both a 20-credit and a 20% threshold. A zero prior mean suppresses the percentage. Spike detection compares a day to up to eight previous occurrences of the same weekday. It requires three earlier matches and an excess of at least 50 credits, half the median and three median absolute deviations. These are screening rules, not probabilities. Holidays and changing workloads can generate false alarms.

Supply `--prior` for the 28 consecutive UTC days immediately before cycle start, using the existing daily totals format. This history informs weekly evidence only. It never enters billed usage or the intervention forecast. Without enough comparable days the view reports limited evidence. Investigate a flagged day to compare recorded department contributions against the preceding week. The largest increase does not establish responsibility for an anomaly.

`--budgets` requires `--teams`. Use [the JSON directory](../examples/budgets.json) with one entry per case-sensitive department. The inclusive active period must lie inside the billing cycle. Supply a positive credit budget, a review threshold percentage greater than zero and no higher than 100, and an optional owner. Missing team coverage is unallocated usage. Any team-level utilization is a lower bound when its activity was not fully attributed. A threshold crossing creates one incident per team, owner, period, budget and threshold. The local outbox contains previews for open, assigned incidents only. Refresh replaces them without duplicating them. Acknowledging or resolving removes a preview. A snooze lasts until the next completed UTC day. Reopen manually as needed. There is no external transport.

Each sync upserts one rolling seven-day Markdown brief keyed by billing cycle and ISO week of the last completed day. In **Weekly brief**, switch between the original sync brief and your current plan. The former uses the default forecast assumptions. The latter includes the selected target, assigned owner and review date. Download Markdown or print. Keep copied briefs private.

## Financial records

Use `--ledger private/statement.json`. Follow [the complete fictional example](../examples/statement.json). Inputs are reviewed local files. The four adapters below do not make live provider requests. Each entry in `sources` wraps a provider record in these common fields.

| Field | Meaning |
| --- | --- |
| provider | OpenAI API, Anthropic, Gemini or Cursor |
| account | A stable local billing account identifier |
| start, end | Inclusive UTC service dates, YYYY-MM-DD |
| currency | Uppercase three-letter currency |
| type | usage |
| data | Provider payload described below |

Use decimal strings for exact costs. Confirm that each file contains all intended records and that account scope and periods match. Combine pages before import, preserving every bucket exactly once and setting terminal pagination only after verifying completion. Do not include overlapping source periods, duplicated aggregates or unrelated purchases. Use a statement from one organization per dashboard.

| Provider | Supported file shape and evidence | Verification |
| --- | --- | --- |
| OpenAI API | [Costs API](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs) daily UTC buckets. Sum results[].amount.value in the matching currency. | Synthetic API response |
| Anthropic | [Legacy organization cost report](https://platform.claude.com/docs/en/manage-claude/usage-cost-api) daily starting_at and ending_at. Divide the amount in fractional cents by 100. Never substitute list-price data. | Synthetic legacy API response |
| Gemini | [Google Cloud billing export](https://cloud.google.com/billing/docs/how-to/export-data-bigquery-tables/standard-usage) transformed by the operator into one gross cost per date, Gemini SKU and currency. Filter to the intended account and service. Provide explicit confirmed zero days. Keep credits and prepayments separate. | Normalized synthetic projection, no raw BigQuery importer |
| Cursor | [Admin filtered usage events](https://cursor.com/docs/account/teams/admin-api) complete single page. Sum chargedCents only for chargeable events in the period. Never sum model cost a second time. Exclude seat charges. | Synthetic event response |

For `invoices`, use the same first five fields plus `invoice`, `line` and a signed `amount` in major currency units. Use stable identifiers. Exact duplicates are listed and excluded, conflicting duplicates fail. Type may be usage, tax, credit, adjustment, seat or commitment. Credits are negative. Adjustments may have either sign. Only usage is compared to recorded provider costs. The other lines appear separately and enter the invoice total once. Match keys include provider, account, currency, service period and charge type. There is no FX conversion, date prorating or automatic mapping to ChatGPT Enterprise credit usage. Values are compared exactly, including sub-cent differences. A small discrepancy may reflect invoice rounding.

**Savings evidence.** Forecast avoidance compares two modeled outcomes. Drift compares newly observed credits with a frozen plan. Invoice matching compares service records with billed amounts. For a reviewed saving, supply an optional `evidence` row with the matching service key, a positive comparable `baseline` in the same currency, `basis`, `reviewer`, separate `baseline_reference` and `evidence_reference` labels, and true booleans for `approved` and `comparable`. The reviewer must verify comparability of volume, service level, period, currency, terms and supporting records. Only a fully matched service charge below the approved baseline qualifies. The app checks the declaration and arithmetic. It cannot authenticate a reviewer or independently inspect referenced records. Keep `evidence` empty when comparability is uncertain.

## Upgrade, tests and rollback

Existing plan JSON is still accepted under Plans. New saves wrap the original snapshot inside `plan` with `format` set to `review-v2`, optional `owner` and `review` metadata. Older releases can read the nested plan by itself. No change to the CLI v1 JSON contract.

Run `python3 -m unittest discover -s tests -v`. For optional browser regression testing, launch the default demo on port 8765 in an isolated copy. Use Node with Playwright and Chromium installed, then run `node tests/browser.cjs`. Optional `CHROMIUM` selects a browser executable and `SHOTS` names an existing screenshot directory. The script changes fictional queue states and downloads fictional plans in a temporary browser profile. Use a fresh demo state.

To roll back, stop the foreground process, back up private inputs and state securely, then run the previous local revision 4dbe191 in a clean checkout. It does not use the new SQLite files. Never commit the database, exported records or private brand references. Inter is bundled under the [SIL Open Font License](../web/Inter-LICENSE.txt).
