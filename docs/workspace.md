# Find your way around yawn.spend

Start with `python3 dashboard.py --demo`. The printed address opens [Home](http://127.0.0.1:8765/home). The name of the flag comes from the local sandbox. You can start with your own de-identified file. Home requests only static assets. An empty [Workspace](http://127.0.0.1:8765/workspace) waits for your input.

## Bring the files you have

[Drop Excel, CSV, TSV or flat JSON exports](ordinary.md) to check itemized bills, inspect column choices and add supporting evidence. The newer intake has its own limits and optional browser-local layout memory. To compare against a saved approval, try [separate operational records](operational.md). The daily CSV and manual paths below retain their original rules.

## Check the sample bill

1. Save the [synthetic CSV](../web/inbox/charges.csv) and select **Choose files**. The preview shows $247.75 across September 1–3, 2025. Provider A contributes $152.75 and Provider B contributes $95.
2. Select **Compare with a budget**, enter `250` for those dates and choose **Compare**. Select **$2.25** or **Check the math** to inspect the addition and subtraction. You can also use Tab and Enter.
3. Choose **Open analysis** to make the preview active. **Change budget** lets you edit or remove the comparison without choosing the file again. Only the recorded total and the new budget are needed for the calculation. The comparison leaves planner targets, invoices and provider limits untouched.

![The sample bill is $2.25 under budget. Provider A accounts for the larger share.](workspace.png)

**Try a missing day.** In a copy, delete the September 2 charge. Choose **Change source**, select the copy and compare it with the same budget. Only $152.75 is recorded. Check the math to find the missing date. Ask for the day's records before treating the difference as money available to spend. The file alone cannot establish whether there are missing charges on represented days or outside its first and last dates.

A replacement stays separate until you open it. If a check fails, correct the indicated field and retry the same file or return to the previous analysis. In a CSV, data row 1 follows the header on file line 2.

## Which provider changed the bill?

Try these de-identified fictional exports in [Workspace](http://127.0.0.1:8765/workspace). Save the raw CSV files first.

1. Choose [current.csv](../examples/periods/current.csv). North accounts for $265.15 of $602, just $3.90 more than South. Select a provider to see its daily totals. This file alone cannot tell you whose charges grew.
2. Choose **Open analysis** and **Compare with an earlier period**. Select [earlier.csv](../examples/periods/earlier.csv). These examples cover the same accounts, billing basis, filters and aliases. Review both periods, confirm the scope and choose **Compare periods**.
3. South increased by $100 while North fell $15 and Harbor fell $5. Select **Check South on Tue, Feb 3**. The matched Tuesdays explain $89.75 of the rise. The Fridays explain $10.25. Check usage and rates separately to investigate why. Press Escape or **Close details** to return.
4. Select **Check the math** to reconcile $522 + $100 − $20 = $602. A budget of $580 puts this bill $22 over. Change it to $625 and the bill is $23 under. The contribution of each provider stays the same.

![The largest expense is North, while South accounts for the increase. Its matched days explain the full $100.](drivers.png)

**Try an incomplete export.** Choose **Change source** and select [incomplete.csv](../examples/periods/incomplete.csv). Only February 9 and 13 have entries. The $366.25 recorded is $33.75 below $400. Request the February 10–12 records or verify no activity. The application withholds the full-period verdict and period comparison.

**To brief someone**, open **Prepare a note for the budget owner** after opening the bill. Review dates and amounts for sensitivity. Including a provider alias requires opting in. Only **Copy note** requests clipboard access. If the browser declines, use the selected text. The application sends nothing. The operating system may retain or synchronize your clipboard.

### How to interpret the finding

| Evidence | What to do first |
|---|---|
| Missing dates, incomplete allocation or a disputed statement | Verify the missing records, split or statement before deciding. A budget comparison describes only the supplied amounts. |
| One charge CSV | Read the ranked provider totals, then check the largest observed provider-day against the statement. Exact ties are acknowledged. A large amount by itself does not imply waste. |
| A name appears in just one export | Check the aliases and export scope. **Absent** means no matching entry. Its signed amount contributes to the arithmetic difference. This cannot establish a provider started or stopped. |
| Two comparable files | Read the current leader separately from change. For a rising or level total, inspect the largest increase. For a falling total, inspect the largest decrease. The action opens one example when contributors tie. Offsets remain visible even if the net is zero. |
| No movement in provider totals | No change is indicated at this level. Dates can still differ. All-zero spend has no percentage shares. A zero budget has no relative difference. |
| Detailed JSON | Verify eligibility first. Review the selected plan's largest modeled net contribution, owner, quality and downside. With no changes selected, inspect an optional plan or why changing would cost more. Setup can erase a gain. Use the [follow-up checks](follow.md) for a subsequent invoice. |

The [validator](../opportunities/intake.py) requires an earlier, nonoverlapping, equal-length interval in the same currency, with entries on every calendar date in both windows. A weekend between two workweeks is fine. Confirm equivalent accounts, terms, filters and aliases yourself. The application cannot verify export completeness, including missing rows on represented dates or missing days outside the supplied dates. Different starting weekdays permit a totals comparison only. No currency conversion, normalization or fuzzy alias matching occurs.

The [calculation](../opportunities/drivers.py) uses integer trillionths. For each provider it keeps up to eight largest daily totals per file, breaking equal amounts by earliest date. The exact remainder includes all other observed days. Each daily amount can combine multiple rows. Dates are paired only at the same calendar offset, with matching weekdays and a displayed observation on both sides. A subset of pairs may explain only part of the change. The browser chooses the largest displayed pair in the direction of the change. Displayed shares use recorded period spend and round to a tenth of a percentage point. The server checks consistency of the bounded summaries. It cannot authenticate them or reconstruct omitted dates.

**Change earlier period** keeps the current comparison until a valid replacement is confirmed. **Remove comparison** drops the reference and leaves the bill and budget in place. The reference has no budget, approval or planning authority. A canceled replacement preserves the analysis. Activating another source, clearing the session, expiry or reload discards the comparison. No raw CSV is required for drill-down.

## Trace the bill to work

[Attach workflow evidence, compare actual periods and test a model change](workflow-review.md). Keep the original charges and budget while adding a reporting CSV or scenario. An uploaded model switch must pass the strict quality policy. The fictional walkthrough retains historical screening.

## Choose the evidence you have

| What you have | What you can learn |
|---|---|
| One completed period | Enter inclusive dates, a currency code and actual spend. A budget adds an exact over/under comparison. Optional provider amounts can leave a visible remainder. |
| [Charge spreadsheet](../web/inbox/charges.csv) | Replace the example rows and choose the saved CSV. Check dates, rows, currency and total. The preview includes the provider breakdown and an optional budget comparison. Gaps are unknown. |
| [Daily credits](../examples/daily-credits.csv) | One total per UTC day with no gaps or duplicate dates. The preview shows the highest daily total and identifies ties. The forecast validator checks coverage. Pricing requires a compatible [plan](../README.md#1-set-the-billing-assumptions). |
| [Spend JSON](evidence.md) | Check the statement, ownership and supporting records. A missing agreement, stale evidence or disputed amount can limit the analysis. |
| [Opportunity scenario](opportunities.md) | Reprice supported independent contracts, inspect quality, protect calls and rehearse changes. A [second comparable invoice](follow.md) supports a follow-up comparison. |
| No data | [Try the fictional example](http://127.0.0.1:8765/demo#allowance). Each fixture has its own clock, units and database context. |

**How to prepare the narrow daily CSV.** Choose UTF-8 with comma separators. Save one header and one record per line, at most 100,000 records, 512 characters per line and 16,000,000 bytes per file. Remove extra columns, blank rows, formulas and private fields first.

- For charges use only `date,provider,amount,currency` in any order. Also recognized are `charge date`, `service date`, `vendor`, `provider name`, `cost`, `charge` and `currency code`. Match unfamiliar headings by column letter. A recognized heading stays fixed. Ambiguous or unsafe fields can require editing the spreadsheet. For credits use only `date,credits`.
- Use completed UTC days in YYYY-MM-DD format. Charge coverage runs from the first to the last supplied date inclusive. Never fill a missing day with zero unless verified. Detailed JSON instead uses an exclusive end.
- Use major currency units, a decimal point, at most 15 whole and 12 fractional digits, no signs, grouping, exponents or currency symbols. Use one three-letter uppercase code per file. Syntax is checked without a currency registry or exchange rates. Zero is a value. Omit an unknown manual budget. This format cannot represent rebates or refunds.
- Give each provider a short nonpersonal alias. Keep capitalization consistent. Use up to 100 providers. Check identical charges on the same date for the same provider before combining confirmed amounts. The app rejects duplicates instead of silently deleting them.
- A ranking describes recorded spend. It cannot identify waste or prove a saving. Add workflow attribution, contract prices, eligible and protected volumes and paired evaluations for a supported simulation.

**Local data boundary.** Files are decoded in the page and checked by a Python server on loopback. Use this only on a trusted single-user machine. No accounts, telemetry, provider access or background sync are required. Remove names, messages, prompts, filenames embedded in data, secrets and keys yourself. Validation cannot reliably recognize sensitive data disguised as an alias.

Manual and CSV checks are stateless on the server. They use exact decimal strings and integer arithmetic. The open summary lives in the tab. Selecting a replacement does not approve it. Confirm only after checking the preview. **Return to analysis** recovers the prior result after a failed replacement. **Clear session** requires confirmation. The example opens separately when you have a result.

Reload closes browser imports. Reopen the source to resume. Sessions expire after an hour, including JSON preview time. The server can retain validated JSON in process memory until forgotten, evicted, expired or stopped. The preview, opening and active pools each have three slots, so opening other tabs can require earlier reentry. A configured operator file remains on its original path. Local approvals, quotes, owner reviews and audit history can persist under `private/`. Clearing the page leaves them and any downloaded exports intact. Protect that directory and your downloads.

## Addresses and detailed decisions

- `/home` explains the tool. `/workspace` and a plain `/inbox` bookmark start empty. Explicit historical demo links such as `/inbox#usage` remain available. Uploaded evidence is never put in a URL. Reopen a matching file before using private links.
- `--demo --opportunities PATH` still opens the configured source at `/inbox`. An explicit `/demo` loads the isolated fictional book. Private credit mode keeps the original root and blocks the sandbox routes.
- For a combined simulation, choose **Review … alone** on a specific record. Check its action, source ID, full bill and setup fee against the combined plan. The best independent alternative can be different. The separate confirmation binds the action and review context. It records one local rule. Pause or roll back from the receipt. Previously paused rules remain paused when rolling back this type of review.
- Use **Data** inside the full analysis for replacement, recovery or a return to empty Workspace. All these simulations leave provider settings and traffic untouched.


| Need | Route or control | What to check |
|---|---|---|
| Learn by doing | Start walkthrough beside Plan settings in the built-in demo | Exit at any time. Restart keeps the selected plan. Reset demo choices restores defaults and clears filters and the in-memory comparison. Neither erases reviews or approvals. |
| Read the gap and compare portfolios | `/demo` or `/inbox#opportunities` | The service period has closed. Each strategy asks what would happen if it repeated. Edit budget, reserve, setup limit and protected workflows under Plan settings. |
| Inspect one action | Select the workflow in the proposal | The evidence table includes other available choices. Approval uses only the exact selected action. |
| Rank and investigate | `/inbox#usage` · Explore | Search, group, choose spend or compatible native units. Filters contains the previous dimensions and dates. Select a name to open evidence or matching rows. Back restores the non-actor investigation in the current page. Show account aliases is explicit and temporary. |
| Manage a standalone rule | All workflow decisions · `/inbox#opportunities?row=triage` in the demo | The individual offer can differ from the portfolio selection. View evidence, inspect the history, preview, approve, export, pause or roll back. Member edits invalidate a grouped rollback. Private links omit raw row IDs and need the matching loaded file. |
| Assign the investigation | `/inbox#owners` · Reviews | Select the record and check scope. Start, resolve or reopen the local owner review. No notification is sent. A review concerns the supplied owner mapping. |
| Compare later evidence | Check the next bill · `/inbox#follow` | Use a fictional scenario or preview an adjacent local invoice file. Inspect coverage, fees, credits, disputes, documented implementation and matched variance. Export comparison JSON before changing the selection. |
| Reopen a past decision | Reviews → Compare a past approval | The latest matching [archived approval](archived.md) is read-only. It remains historical even after rollback. |
| Share a case | Brief & export | The current scope drives the print view, CSV and JSON. If a plan includes more than four workflows, see the detailed exports for the full list. Organizational labels can still be sensitive. |
| Validate an operator file | Data · [format](evidence.md) · [two-period example](follow.md) | Select de-identified JSON only. See [fixed rejection messages and recovery](import-feedback.md). Inspect period, currency, ownership, coverage and statement delta. A bare spend file supports exploration. Pricing requires complete supported terms and evaluation evidence. Returning to the original source discards page selections. |
| Inspect experimental results | Footer → Risk study · `/inbox#study` | Published cases, comparison and JSON remain available. The challenger is separate from the planner. |
| Forecast credits | Footer → Credit forecast · `/` | Original April forecast, usage, owners, tracking, invoices, backtest and exports. Private credit mode retains its demo restrictions. |
| Rehearse the June cycle | Footer → June planner · `/june` | Northstar scenarios, economics, constraint optimization, replay, plans, invoices and exports. |
| Backtest | Footer → Stress lab · `/lab` | Year, blind replay, comparisons, study, bookmarked cases and settlement diagnostics. |

## Command-line tools

All existing entry points remain available. Run the commands in their original units.

- [Forecast and operations](../README.md#choose-a-starting-point) cover `forecast.py`, `dashboard.py`, `backtest.py` and offline ledger or usage files.
- [Evidence import](evidence.md), [opportunity analysis](opportunities.md), [shadow gateway](shadow.md) and [owner review](review.md) preserve their input and export contracts. The ranked standalone JSON remains available with `python3 -m opportunities`.
- [Planner reproduction](portfolio.md) enumerates feasible combinations. [Follow-up fixtures](follow.md) generate two new synthetic windows.
- [Stress testing](stress.md) and the [risk protocol](risk.md) preserve `stress.py`, `verify_stress.py` and `risk_study.py`.

## Upgrade and recovery

Stop the process before copying state. Keep the entire private directory with its matching source release. Existing individual rule events remain readable. Portfolio events use a separate scope in the same append-only table. There is no destructive conversion. For a code downgrade, restore the matched backup. Do not run older writers against newer receipt data. A changed source may show transition metadata while withholding prior receipt content. Retain exact original files for historical review. [See reversal semantics](approval.md) and the [security boundary](../CONTRIBUTING.md#trust-boundary).
