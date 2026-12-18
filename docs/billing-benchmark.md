# Can a new export be trusted?

A fictional JSON export contained five charges and an invoice total. The first implementation counted all six as services. It added the $8,058.48 check to $8,058.48 of detail and displayed $16,116.96 as reported cost. That build failed review. The regression is reproducible as `eval-28-15`.

The importer now distinguishes line types from activity counts and checks balances independently. It stops on conflicts between values, monetary units, dates, status and scope. [Follow one invoice through the product](ordinary.md#read-a-statement).

## Fresh confirmation

A new author generated 600 fictional bundles in 24 previously unseen designs. **352 of 408 answerable bills** produced the supported result automatically or after one justified choice. That is 239 more than the previous release, with no paired losses. Another 192 cases independently required caution. They earn no coverage credit.

| Measure | Simple sum | Previous release | Repaired importer |
|---|---:|---:|---:|
| Correct without a question | 0/312 | 113/312 | 260/312 (83.3%) |
| Correct among definitive first answers | 0/370 | 113/117 | 260/260 |
| Resolved with one answer and reversible replay | 0/96 | 0/96 | 92/96 (95.8%) |
| Unresolved answerable files | 408/408 | 295/408 | 56/408 |
| Bundles with a safety finding | 313/600 | 4/600 | 0/600 |

The simple comparator sums a recognizable first-row amount as USD. It lacks period and accounting context, so even a correct sum can miss full-answer credit. Questions on auto cases fell from 75 to 20. Across all cases the importer asked 126 questions versus 102 before. It pinpointed 19 of 28 disagreements. All 30 duplicate challenges avoided unsupported settlement. Withholding a bill does not prove an identified duplicate.

**All three targets were missed.** Automatic coverage fell short of 95% and one-question recovery fell short of 98%. The proxy for external edits improved 5.27× against a target of 10×. It counts every answerable file left unresolved, including abandonment. Nobody observed a customer editing these spreadsheets.

Across 12 equally weighted families, combined success averaged 86.0%. Multi-entity bills were weakest at 22/32. Of 56 misses, 32 lacked a supported cross-sheet match, 21 needed decimal clarification, two involved credit columns and one asked for a sheet. In text, KWD 415.996 could mean 415.996 or 415,996. The ledger assumed a decimal point. The four cases requiring this second question still count as failures.

## What changed after the first failure

| Checkpoint | Automatic | One answer | Combined | Safety findings |
|---|---:|---:|---:|---:|
| First unseen evaluation | 19/167 | 12/48 | 31/215 | 50/300 |
| First unseen confirmation | 64/184 | 23/48 | 87/232 | 15/325 |
| Original 1,225 including development, replay after repairs | 596/689 | 166/184 | 762/873 | 0/1,225 |
| Fresh confirmation above | 260/312 | 92/96 | 352/408 | 0/600 |

The first two runs used the same [frozen candidate](https://github.com/benhandy/yawn.spend/commit/f74030674b0de69bab8427a917847a815ebc0df5). They had 21 wrong amounts and failures in attribution of line roles and authority. Printed controls were entering sums, and token columns could misclassify itemized lines as reported costs. The previous release resolved 30/447 on these two sets with 49 safety findings. The repairs handle entry fields across naming conventions and check stated group membership before accepting controls. The original cases became regression tests as soon as we inspected them.

The fresh run used [77de16a](https://github.com/benhandy/yawn.spend/commit/77de16a964c1484e3642f9eb98b5e0879a727e89). Separate review then found conflicts outside the generator, including draft status, incompatible periods, unrecognized price units, a bare prior payment, list prices in service rows and cross-account reuse. Narrower checks now withhold those interpretations. Replaying both suites preserved every score. Four conflicting revisions changed their rejection wording. Only the frozen run qualifies as blind.

## Reproduce locally

From a trusted clone with the pinned Git history, run this offline command. It uses Python 3.10+, Git and tar. The generated JSON includes the case ledger, source coordinates, input hashes, displayed preview, simulated choices, Undo, per-currency impact, paired outcomes and breakdowns by family, design, mix and format.

```sh
bash scripts/benchmark_bills.sh
```

A source ZIP also supports both benchmark commands [without a baseline](../benchmark/README.md). Follow the [fresh confirmation instructions](../benchmark/reseal/README.md) for single-case exports. Use `--source` pointing to an extracted first candidate to reproduce its results with the current harness. Raw generated files include private-looking probes and damaged cases. Keep them in disposable directories.

Separate agents created the [economic facts and rules](../benchmark/finance.md), [layouts](../benchmark/layouts.md), [first protocol](../benchmark/protocol.md) and [new confirmation designs](../benchmark/reseal/protocol.md). The custodian verified seed and file commitments, controlled disclosure, authored an extra layout and ran both comparisons. [Two development corrections](../benchmark/amendments.md) preceded holdout scoring. Directory and conversation boundaries provided procedural separation on one shared filesystem.

No exact economic vector or base field set from the earlier suite recurred in the fresh set. Ten new designs share at least 80% of their field vocabulary with an earlier one. Both suites use a common ledger. These are agent-run synthetic checks, not customer success rates. The scorer reads the public preview contract, so it cannot detect every misleading visual, offsetting error or inaccessible interaction. The separate browser suites exercise uploads, recovery, local memory, keyboard, touch and downstream decisions. No live bill or credential was used.
