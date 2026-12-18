# What happened on the next bill?

A forecast is an expectation. A shadow rule records a rehearsal. An invoice is a charge. The comparison keeps these facts separate.

In the fictional Harbor case, routing Support triage was projected to cost $608 plus $100 setup. The next window shows $1,200 all-in. Recorded cost minus plan is **+$492 adverse variance**. There is no evidence that a provider implemented the proposed action. The variance alone cannot establish a missed saving. The lower-demand example halves the workload and cuts the service charge to $600. Under the old terms those 5,000 calls would already cost $600.

For a saved simulation, [check quality and the measured rollout](outcomes.md) with follow-2. Reopening the exact original file in Workspace offers **Check next invoice** directly. The instructions below describe the original charge comparison.

## Reproduce a comparison

Use the built-in fictional replay or supply a local follow-up file. Each comparison reads the current selection. Changing the strategy changes the comparison basis. Preserve the original [approval receipt](shadow.md) for a historical decision. Follow-up analysis never modifies it.

Use **Data** to preflight the baseline, then **Open validated source**. Choose **Check the next bill**, select the later file and check the preview before choosing **Use comparison**. Incorrect files leave the prior comparison in place. To revisit an approved plan, load the exact baseline and choose **Reviews → Compare a past approval**. The [read-only archive](archived.md) can recover the original estimate after its authorization expires. Select the later file again. The comparison itself stays in page memory.

Generate optional fixtures from the repository root. Write only to new paths in a private directory.

```sh
umask 077
mkdir -p private
python3 -m evidence.follow > private/demo-follow.json
python3 -m evidence.follow baseline > private/fictional-baseline.json
python3 -m evidence.follow later > private/fictional-later.json
```

- Use `demo-follow.json` only with the built-in Harbor replay. Its simulated clock is August 1, 2025. The stale scenario advances that clock by nine days.
- To exercise the private import path, generate both fictional files on the same UTC day. Use `fictional-baseline.json` as the starting file and `fictional-later.json` for the comparison. They model adjacent three-day periods ending today at midnight UTC. The generated source name `synthetic-import` is reserved for this example. Both files contain only invented data.
- Real operator files use their actual dates. The baseline must still qualify for a fresh plan and the later window must be closed. This limits direct comparisons to closely spaced windows while the seven-day freshness gate is active. A past month with a stale baseline cannot be reapproved or repriced via this path. Never change dates to obtain an eligible result.

## Follow-up file contract

A `follow-1` JSON document has exactly five keys. Generate the full demonstration file above for an example.

| Key | Meaning |
|---|---|
| `schema` | Literal `follow-1` |
| `simulated` | Boolean. Use false for real, de-identified operator data. Only fictional evidence can enter the built-in replay. |
| `evidence` | A full [spend-1 source](evidence.md) for the next window. Its statement covers service charges only. |
| `lines` | Complete invoice lines scoped to this source. Every line carries a unique opaque `id`, a `row` matching a stable service row ID, a `kind` and an `amount` in major currency units as a decimal string. |
| `implemented` | A list of external implementation declarations. Use an empty list when unknown. Each declaration requires the stable `row`, exact `action` (`route`, `clean` or `both`) and an opaque `reference` to the operator's record. |

Example lines for a single fictional workflow follow.

```json
[
  {"id":"bill7-line1","row":"triage","kind":"service","amount":"1200"},
  {"id":"bill7-line2","row":"triage","kind":"setup","amount":"100"},
  {"id":"bill7-line3","row":"triage","kind":"credit","amount":"-2.000001"},
  {"id":"bill7-line4","row":"triage","kind":"adjustment","amount":"0.001"}
]
```

Service and setup are nonnegative. Credits must be negative. Adjustments can have either sign. Include an explicit zero service line for a zero charge. An omitted ancillary kind asserts zero charges of that kind. Use this format only with complete source lines and independently established mappings. Every line inherits its provider, product, account, currency, project and period from the referenced service row. Reject ambiguous joins at the source. Keep unrelated accounts and taxes separate in the [invoice ledger](operations.md). Exact duplicate line IDs with identical content are counted once. Conflicting duplicates fail validation.

Money calculations use integer millionths of the billing currency. Finer nonzero fractions or unsafe display magnitudes are rejected. Every row is checked against the stable identity, source, account, project, model, workflow, team and owner in the proposed plan. The periods must touch, the revision must increase and recording time cannot move backwards. Keep row IDs stable across both windows. Separate providers and currencies never offset one another.

## Interpret the result

- The comparison covers **changed workflows only**. Whole-workspace projections include unchanged spending. The service residual equals billed service less recorded service. Actual all-in cost adds setup and signed credits and adjustments once. A missing service line prevents a complete actual total.
- The volume-adjusted reference reprices observed requests using the original contract with no intervention. The calculation preserves the original allowance, tiers and minimum. A different workload mix or service level can still invalidate causal conclusions.
- Variance requires a matched statement, complete scoped service charges, fresh evidence and unchanged request and distinct outcome counts. If any selected row is incomparable, total variance is unavailable. Comparable rows retain their individual results. Check per-row exceptions even when signed residuals cancel.
- A matching implementation declaration is an operator assertion. The application cannot authenticate that reference. A different declared action blocks the comparison. The amount of verified savings always remains unknown. An owner can still investigate the recorded difference in a [local review](review.md).

The follow-up calculator runs in memory. It returns no actor aliases, raw invoice identifiers or implementation references. Protect organizational labels, source files and exports as sensitive data. Never submit real names, credentials, free text, message content or provider payloads.
