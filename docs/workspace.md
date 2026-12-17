# Find your way around yawn.spend

Start with `python3 dashboard.py --demo`. The printed URL opens the decision workspace. Each fixture has its own clock, billing units and database context. Follow the same workspace from a recorded statement to a modeled change and then to the next invoice.

| Need | Route or control | What to check |
|---|---|---|
| Learn by doing | Start walkthrough beside Plan settings in the built-in demo | Exit at any time. Restart keeps the selected plan. Reset demo choices restores defaults and clears filters and the in-memory comparison. Neither erases reviews or approvals. |
| Read the gap and compare portfolios | `/inbox` or `/inbox#opportunities` | The service period has closed. Each strategy asks what would happen if it repeated. Edit budget, reserve, setup limit and protected workflows under Plan settings. |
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
