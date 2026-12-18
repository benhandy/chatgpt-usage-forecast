# Which work is worth changing?

Start in [Workspace](http://127.0.0.1:8765/workspace) after running `python3 dashboard.py --demo`. All examples below are fictional. No provider calls, credentials or live changes are involved.

## Try the decision in two minutes

From the repository root, choose a new folder for these two local files. The commands generate fictional dates against today's UTC clock.

```sh
mkdir workflow-example
python3 -m evidence.follow baseline --strict > workflow-example/current.json
python3 -m evidence.follow later > workflow-example/later.json
```

1. Choose **current.json**. The preview distinguishes the largest workflow from the first model investigation. Open the validated source. Research synthesis sits inside a paid allowance. The service charge stays flat and a switch adds $140 in setup.
2. Open Support triage. Compare **Keep**, **10%** and **Full**. At 10% of eligible work, $59.20 in lower service cost cannot cover $100 setup. The first period costs $40.80 more. At 17% the difference becomes $0.64 less. At 100% the estimate is $708, down $492. The whole bill would still be $148 over budget.
3. Expand **Check the math**. Inspect the 600 fictional paired cases, the 30 observed fallbacks and the assumptions behind the risk limit. Click the owner note to inspect exactly what could be copied. No message is sent.
4. Choose 17% and **Review simulation**. Confirm $0.64 and the precise calls in the quote. Close without approving. Open **Check the next bill** and compare the later export. This is a synthetic reconciliation exercise. Check missing implementation records or a change in demand before attributing any difference to the decision.

Without `--strict` the original fixture loses a previously successful case. Importing it blocks the switch even though the historical screen passed. The separate `/demo` walkthrough preserves the legacy benchmark, which can accept limited losses. Its results must not be used as quality assurance.

## Start with a bill

- **Charge CSV.** The daily charge file shows who billed you and when. Open it and optionally add the earlier bill and a budget. For periods without missing days, **Add workflow details** accepts a complete spend-1 JSON document, a scenario JSON or the downloadable reporting CSV. A provider spike alone cannot identify the workflow behind it.
- **Workflow CSV.** Keep this exact header. One row covers a distinct provider, product, account, workflow and deployed model for one period. Leave workflow and model blank when unknown. Use case-sensitive aliases. Periods use completed UTC days, with the day after the last included day as `end_exclusive`. The reporting adapter uses that boundary as its record timestamp because this format carries no observation timestamp. Reporting rows cannot authorize a switch. Use [the detailed format](evidence.md) when true record times matter.

```csv
workspace,source,revision,start,end_exclusive,currency,provider,product,account,workflow,model,amount
Lab,ledger,2,2025-06-01,2025-07-01,USD,North,API,acct-1,Indexing,Small-v2,105.50
Lab,ledger,2,2025-06-01,2025-07-01,USD,North,API,acct-1,,,17.25
```

- **Match before attaching.** The dates, currency and provider amounts must reconcile. The operator must confirm accounts, aliases, filters and billing basis. The check cannot authenticate the files. Missing reporting-only amounts appear as unmatched charges. Detailed records explain existing money once. Charges stay at their original posting dates. The bill budget takes priority. Removing details restores the original charge investigation.
- **Compare earlier workflows.** The earlier export stays read-only. Provider-level charge CSVs alone cannot establish workflow growth. Match workspace, source, currency and account group set with the same period length, earlier service dates and consistent revision order. Row matches also require the same ID, account, product, provider, project, workflow, model, allocation kind, team and relative service window. A changed label is unmatched. Current-only amounts less earlier-only amounts reconcile the remainder. The provider and workflow comparisons stay separate.
- **Update evidence.** Add the statement, complete independent contract terms and matched tests in a higher revision of the same source. Preserve account amounts. Stable records retain their comparison. Changed records or statement status reset the comparison. Recheck planning limits after updating. A different source goes through **Data**. Do not change dates to revive stale evidence.

Use approved non-personal aliases only. Keep raw text, keys, case content and credentials out. Workspace, source and account IDs use 1–64 ASCII letters, digits, periods, underscores or dashes, beginning with a letter or digit. Use UTF-8 files up to 16 MB and 100,000 records, including normalized size limits. Reporting amounts are decimal strings in major units. The dashboard requires exact integer millionths. Use the evidence tools for finer precision. Budget, setup, minimum, fixed charges and unit prices in scenario JSON use integer millionths. See [retention and recovery](workspace.md). Local process memory is ephemeral, while saved approvals and owner reviews persist on disk.

## How to read an estimate

Spend and positive movements are ranked separately. Each perspective partitions the same bill. A model is identified by provider, product and model together. For matched records with positive comparable units, value the volume change at the earlier blended unit price. For comparable groups, first change total volume at the previous weighted price, then redistribute the volume across records at their previous prices. The residual includes blended rate changes, contract thresholds and rounding toward zero to whole millionths. A separate contract reference uses hypothetical price and mix assumptions. Neither calculation proves causality.

The ledger orders positive standalone opportunities by modeled net reduction, then by supported status and record ID. A missing sampling attestation can leave an otherwise strong **offline investigation**. It cannot enter a plan. The [budget solver](portfolio.md) uses its own objective and only eligible actions. Never sum the ledger scenarios. Each row can carry one evaluated model candidate, duplicate removal and a combined action with overlap removed. Multiple alternatives for a shared contract require independent qualification and a contract-level model before use.

Each of 101 integer adoption levels reruns [contract pricing](opportunities.md). The first profitable step is the first strictly positive result. Some larger steps may still lose money. Routing rounds down, fallback rounds up. Protected calls stay put. Service includes fixed costs, allowances, tiers and minimums. Setup applies when an action affects calls. Cost per distinct success assumes unchanged output counts. The owner note is label-free and includes a stop rule. Review is available only for a supported positive step within the supplied rollout and planning limits. The server reconstructs actions and binds quotes to the evidence, policy, scope and adoption. [Approval](approval.md), pause and rollback affect local simulations. Reopen the same source to inspect [prior receipts](follow.md).

## Quality is a constraint

The historical thresholds still apply. Strict routing also requires zero new failures on cases the current model passed. Recoveries on different cases cannot cancel failures. Critical misses, incompatible evidence, stale tests, latency above 450 ms at p95 including fallback, or a fallback frequency inconsistent with pricing block routing. Independently attested duplicates can remain eligible.

Add `validation` inside the evaluation only when the following facts are supported. Download the fictional scenario under **How to add contract and quality evidence** to inspect the complete schema.

- Pin `baseline`, `candidate`, `workflow`, `region`, `dataset` and `rubric` to the prespecified evaluation. Use stable, versioned aliases.
- `prespecified`, `representative`, `independent` and `fresh` are boolean attestations. They mean a locked candidate and protocol, coverage of eligible work, independent business outcomes and previously untouched validation cases. Unique IDs cannot prove those claims. Select a candidate before validation. Use fresh data again before any promotion.

With zero observed losses among n qualifying baseline passes, the one-sided 95% upper limit is `1 − 0.05^(1/n)` under independent sampling with common risk. The local review tolerance of 1% requires at least 299 baseline passes. Eligibility uses the count before display rounding. There is no bound for a missing qualification, fewer than 40 total pairs, a zero denominator or observed loss. This addresses one conditional risk in the sampled population. It does not guarantee production performance, protected cohort coverage or tail latency.

The CLI with `--file`, configured files and uploads use the strict policy. For compatibility the pure Python `book` and `evaluate` helpers retain historical defaults. Pass `strict=True` for new direct calls. The [offline suite](../scripts/verify.sh) tests both policies.
