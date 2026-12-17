# Rehearse a plan safely

After choosing a plan, open its review, check the selected calls and setup, then choose **Approve simulation**. Even when inspecting 75% rollout, the approval covers the original plan. Both actions run locally. Approval simulates the selected work on earlier traffic. The displayed bill remains the historical amount. Nothing is sent to providers, owners or production.

## Check the exact choices

In the fictional Harbor workspace the smallest plan for a $7,300 target should cover two workflows. Check the preview and exported receipt against this table.

| Workflow | Action | Would route | Would suppress | Service | Setup | Modeled reduction |
|---|---|---:|---:|---:|---:|---:|
| Support triage | Route | 8,000 | 0 | $608 | $100 | $492 |
| Invoice extraction | Deduplicate | 0 | 1,500 | $540 | $20 | $160 |

The combined $652 benefit leaves $12 in the budget. The $120 setup has already been deducted. Triage keeps 2,000 protected calls intact and adds 400 fallback calls. Extraction also has a higher-net combined alternative. The minimum-setup selection deliberately leaves that additional routing out. A later comparison should use the selected $560 extraction cost with setup.

## Trust and conflict boundaries

The trusted caller validates current evidence and recomputes the strategy on every operation. It supplies the calculated plan to [the approval service](../shadow/portfolio.py). The service looks up each selected action in the eligible choices for its workflow and requires a positive benefit. The browser never sets prices, eligibility, affected traffic or model quality. One choice per workflow and distinct underlying rule scopes are required.

The preview lasts 15 minutes and fixes a seven-day rule expiry from preview time. Its digest binds the plan, stress outcomes, pricing version, strategy, exclusions, budget, reserve, setup ceiling, snapshot, date and individual rule versions. Raw tokens stay out of stored receipts. Expired or incompatible previews require a new preview.

The [SQLite registry](../shadow/registry.py) takes a single write lock to validate versions, consume the quote and append all member replays and the portfolio record. An exception rolls back the entire operation, including quote consumption. Repeating an approval for an unchanged current plan returns its receipt. A competing approval or a later version cannot reuse that quote.

## Reversal and recovery

- Each workspace, source and currency has one portfolio slot per local database. Roll back an active or paused portfolio before replacing it. If the comparison settings have changed, restore its original selection before editing. Resolve any conflicting active individual rules separately.
- Pausing or rolling back a portfolio changes all its unchanged members together. A prior paused individual rule returns paused, provided it is still valid. Otherwise the affected scope has no rule.
- Single-workflow controls remain usable. A later individual edit breaks the group binding. The portfolio then reads **changed**. Inspect remaining members and manage them individually. Group rollback cannot overwrite newer individual decisions.
- Expired or stale evidence never authorizes a new activation. Historical receipts retain their original values. A stale receipt is evidence of a past simulation only.
- Rule history is append-only. The current view includes the latest 50 transitions. Existing single-rule databases require no destructive migration. Stop all writers and back up local state before upgrading. Roll back code with its matching backup, since older code does not understand portfolio membership.

The export is a private audit artifact. It can contain account context, owner labels and workflow identifiers. Digests detect accidental changes. This single-user program cannot authenticate the approver, verify input truth or protect against someone with write access to its files. See [individual rules and gateway reservations](shadow.md) for enforcement limits.

Run `python3 -m unittest discover -s tests -p 'test_bundle*.py'` for exact-choice, concurrency, stale-state, receipt-integrity, failure-injection and rollback tests.
