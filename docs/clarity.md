# Designing for a decision

The operator needs to answer three questions. How far off was the bill? What is the least disruptive response? What could make the estimate wrong? Keep the answer visible while leaving the financial proof one step away.

## Interface contract

| Layer | What belongs here | Source |
|---|---|---|
| Context | Workspace, calendar period, demo or local source, closed bill and original budget | [Common formatting](../web/inbox/common.js) |
| Decision | Affected work, owner, setup, estimated reduction, bill and downside | [Plan](../web/inbox/plan.js) |
| Trade-off | Only distinct sets of record and action pairs. Label equivalent goals once. Retain each objective for approvals. | [Comparison](../web/inbox/compare.js) |
| Evidence | Actual units, successes, prices, original terms, quality failures and rejected alternatives | [Workflow](../web/inbox/policy.js) |
| Rehearsal | A fresh server preview, deliberate approval, visible receipt and conditional rollback | [Approval](approval.md) |
| Result | Selected workflows and adjacent charges, separate from the workspace estimate | [Invoice](../web/inbox/bill.js) · [Brief](../web/inbox/report.js) |

Use [the operator guide](workspace.md) to find the other products and clocks. Demo guidance only navigates or restores choices. It uses the current view model and normal approval controls. A user may leave at any point. There is no user profiling or external text generation.

## Read the interactive bill

[Overview](http://127.0.0.1:8765/inbox) keeps the historical bill fixed. Read the two labeled outcomes before using the comparison. Hover or focus either outcome to inspect it. Select with a tap, click, Enter or Space to keep that view while reading. Escape dismisses temporary inspection. Choose **As planned** to restore the original view. A new plan starts at its own estimate.

**Play comparison** connects the proposed changes to their combined effect. Skip to the result with the same button, or interrupt with a direct choice. With reduced motion, playback goes straight to the slower estimate. All visible amounts switch as one between two server quotes. Animation never prices work, modifies the plan, sends requests or saves a choice. **Check the math** exposes the contribution of each workflow, fees and stress cases in text. Opening a workflow shows its eligible calls, protection and limitations.

The black marker locates the repeat estimate. The tick marks the planning target after reserve. The scale is symmetric around the target and fixed for this pair of estimates. It can change between plans. Use the labels for exact amounts, especially for nearly coincident points. Both cases can land on the same side or even coincide. Reduced motion makes the change immediate. Print shows both estimates.

For the initial synthetic Harbor plan the explanation gives this arithmetic in USD.

| Item | As planned | 75% of planned rollout |
|---|---:|---:|
| Recorded bill | 7,940 | 7,940 |
| Service reduction | 772 | 579 |
| Setup | 120 | 120 |
| Support triage net | 492 | 344 |
| Invoice extraction net | 160 | 115 |
| Net reduction | 652 | 459 |
| Estimated bill | 7,288 | 7,481 |
| Against the 7,300 target | 12 under | 181 over |

**What changes when you inspect risk?** Only the local readout. The workflow rows, preview, approvals, invoice and export retain the selected plan. The brief also identifies the slower scenario separately. Approval stores a local simulation. It does not reroute traffic or verify savings.

The [server projection](../opportunities/decision.py) uses the same [pricing](../opportunities/engine.py) that powers the optimizer. Each workflow's planned adoption percentage is multiplied by three quarters and floored to a whole percentage. An 87% plan becomes 65%. Reprice the resulting requests, including contractual allowances and rounding. A chargeable action can round down to zero, removing its setup fee, so a slower rollout can sometimes cost less. Display amounts arrive as integer micro-dollar strings. The [UI](../web/inbox/rollout.js) only converts a balance to floating point for drawing the point.

For a local check, run `python3 -m unittest discover -s tests -p test_rollout.py` and the [browser suite](../CONTRIBUTING.md#reproduce-the-release-checks). Automated checks and simulated first-use exercises do not establish human comprehension, screen reader speech or real account savings.

## Words and numbers

| Display | Meaning |
|---|---|
| Closed period | The record covers a service window ending on or before its recording date. This says nothing about the accuracy of a statement. Windows use UTC and exclusive end dates. Calendar headings include the final service day. |
| Budget / target | Keep the original budget fixed. The comparison target is planning budget less reserve. With no supplied budget, recorded cost is a starting reference. |
| Estimated reduction | Reprice the same workload under the full supported contract and subtract one-time setup. It can differ from the reduction available when a workflow is evaluated alone. |
| Protected calls | Calls in affected workflows that bypass the modeled change. A separate plan setting can exclude a whole workflow. |
| Slower adoption | Each workflow reaches 75% of the planned rollout, rounded down to a whole percentage point. This is a stress test without a probability. |
| Remaining / short | Target less estimated bill. Zero is exactly on target. An absent measure is unavailable, never an inferred zero. |
| Simulation approved | Local rules and the replay receipt were saved. No provider received a command. Approval, implementation and realized savings require different evidence. |
| Over plan | Billed minus expected for the selected workflows. Check demand, credits and comparable coverage before drawing conclusions. A disputed comparison is withheld. |
| Account alias | A source-provided identifier exposed on request. It can be sensitive. It cannot measure employee productivity. |

In the CSV, `target_micros` now subtracts `reserve_micros`. Use `planning_budget_micros` for the earlier pre-reserve amount and `original_budget_micros` for the recorded reference. Do not subtract the reserve twice. The last six columns identify the source, plan basis, invoice mode, row and total comparability, and the absence of verified savings. Snapshot-level fields repeat on every row. Sum only row-level charges and reductions. The base currency comes from the source. The exact plan currently requires USD.

## Visual and accessibility rules

Use the original [three-circle mark](../web/mark.svg), local Inter, paper `#F7F6F2` and ink `#161616`. Keep restrained curves, fine dividers, tabular figures and one dominant action per decision. Align money by column. Use [shared primitives](../web/decisions/main.css), [workspace rules](../web/inbox/main.css), [decision layouts](../web/inbox/plan.css) and [invoice and print styles](../web/inbox/invoice.css). Prefer the 16 px inner and 32 px section spacing tokens. Avoid decorative status colors. Keep the numbers next to every chart.

At narrow widths, keep the two proposed changes, the estimate, both verdicts and the review action together. Preserve long monetary amounts even when the layout needs more lines. Keep labels on reflowed table rows. Make disclosure available by touch and keyboard. Use links for navigation, buttons for changes, named native dialogs, visible focus and explicit recovery. Announce saved decisions and file validation. Let users close the dialog with Escape. Focus the start of the next result page after pagination. Never hide a quality blocker behind a tooltip.

Loading and failure copy should say which evidence is being checked, what remains available, and how to recover. Reopen an expired file in Data. Use the receipt to return to a different active selection. On a limited search, protect additional workflows before rerunning. Incomparable rows stay outside measured results. Print the same selected plan as the screen, including fees and the follow-up subset. Long or unfamiliar inputs can require more than one page.

Run [the release checks](../CONTRIBUTING.md#reproduce-the-release-checks) before changes to these contracts. The browser journeys include keyboard and touch input, reduced motion, CSS zoom, automated accessibility rules and responsive checks. These are regression checks toward WCAG 2.2 AA. Human usability, assistive technology and cross-browser validation remain necessary.

### Check the dollars inside a table

A page can fit a phone while a wide pinned label hides every amount in a scrollable region. At 390 px the old comparison put a 481 px pinned description inside a 328 px viewport. Open **Compare plans → Actions and risks**. On a narrow screen, each test should display both its reduction and the resulting balance without sideways scrolling. The Overview calculation shows the bill and the balance instead. Check both tables, even when the page itself has no overflow.

[The regression](../tests/clarity.cjs) scrolls the dollar cells into view and checks which element is on top. It also verifies that Close stays reachable. A passing DOM text assertion alone cannot catch an obscured number.

![At 390 px each test pairs the estimated reduction with the difference from target, including $459 and $181 short at 75% rollout.](mobile-risk.png)
