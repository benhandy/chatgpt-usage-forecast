# From a deployment record to measured results

Start with one file in Workspace. A deployment with a 68% target records an intention. A routing report with 4,080 switches out of 8,000 eligible calls records a measured 51%. The reports can describe different projects. Check their scope and service dates before drawing a connection. Neither file proves a saving.

## Try the fictional exports

Run this from the checkout in a POSIX shell. The generator requires a new directory. It creates one simulated prior decision through the local quote and approval path. The approval database stays inside the disposable directory. The flat exports contain no receipt.

```sh
app="$PWD"
demo="$(mktemp -d)/ordinary"
python3 -B -m evidence.board_examples "$demo"
cd "$demo"
python3 -B "$app/dashboard.py" --demo --port 8766
```

Open [Workspace](http://127.0.0.1:8766/workspace). Choose `match/invoice.csv`, `match/usage.tsv` and `match/deployment.csv` in any order. The $7,637.44 invoice includes $797.44 service and $100 setup for the selected work. Add `match/routing.csv` and `match/quality.jsonl`. To compare with the prior simulation, include the generated `original.json` in the selection. This is the exact saved baseline with its original pricing and evidence. No later-period JSON document or receipt lookup is needed.

The saved $7,640 goal supports holding at 68%. Previewing $7,500 suggests moving 560 more calls, for 75% overall. The projected next bill is $7,496. The saved goal stays unchanged. See [the calculation and quality rules](outcomes.md).

Each sibling directory represents an alternative history. Use one directory per comparison. In `partial`, the $100.64 overrun concerns the selected work and the $98.08 overrun concerns the whole workspace budget. In `demand`, fewer requests explain the drop. In `critical-dispute`, an additional gain masks a newly failed critical case in the pass totals. The charge disagrees with the service record, and a current matching decision still warrants rollback review. Try `latency` for a pause and `ended` for historical review.

## Ordinary records

The reader accepts a table with column headings or flat metadata records in JSON or JSON Lines. For JSON use an array of objects or a `rows` array. For JSON Lines use one object per line. Do not include prompts, customer data, credentials or evaluation text. Send approved aliases only. Recognition ignores capitalization and punctuation in these generic headings.

| Evidence | Example fields | What can be read separately |
|---|---|---|
| Usage | Date, Project, Model, Requests, Tokens | A single record's counts. Multiple scopes and units stay separate. |
| Deployment | Deployment ID, Project, Model, New model, Effective at, Status, Target percent | A scheduled or recorded target and event time. Include a UTC offset. Rollbacks and several events block simple exposure matching. |
| Routing | Deployment ID, Project, Eligible, Switched, Returns | Switches before returns. Percentages display only when exact whole percentages. |
| Quality | Deployment ID, Case ID, Baseline pass, Candidate pass, Critical | Newly failed and gained cases counted independently. Incomplete critical checks require investigation. |

```json
{"Deployment ID":"release-2","Project":"support","Eligible":8000,"Switched":4080,"Returns":204}
```

## Evidence for a saved comparison

The ordinary comparison adapter supports one independently priced routing decision. See the generator for complete examples. All dates use the same UTC service window. Counts are unsigned whole numbers. Amounts use major currency units with a decimal point unless explicitly labeled as millionths. Supply an explicit zero where a value is known to be zero.

- Every table uses Row ID, Provider, Product, Account, Project, Workflow, Model, Period start and Period end exclusive. Row ID identifies a service record. Model remains the baseline. The invoice adds a unique Line ID, Type, Amount and Currency for each line, including setup. A printed total checks the whole invoice. The adapter accepts service, setup, credit and adjustment lines.
- The usage export has one row per service record. It supplies Workspace, Source, Revision, Recorded, Currency, Service total, Service cost, Team, Owner and the workload fields in the [evidence contract](evidence.md). Service total covers the whole period's service charges separately from setup. Recorded is the UTC recording time. Include every service record for a whole-workspace forecast.
- Deployment, routing and quality share Deployment ID and New model. The deployment needs an explicit target, successful status, offset-bearing Effective at timestamp and Active flag. The pricing engine uses whole UTC days. A partial day cannot establish a full day of exposure.
- The routing row adds Skipped, Protected touched, Terms confirmed, Remaining covered and Extra fee micros. The last field is additional setup in millionths of USD. Remaining covered confirms eligibility, permission and quality coverage for additional calls. Only an exact whole measured percentage can enter this comparison.
- Each paired check includes Dataset, Region, Rubric, Tested, Baseline ms, Candidate ms and Fallback ms. Confirm Prespecified, Fresh, Independent and Representative on every row only when justified. The existing engine checks context, reuse, latency, failure rates and coverage. It accepts at most 5,000 pairs per evaluation.

For advice, the adapter requires exact compatible fields. Recognized alternative identifiers must agree with the service record. Additional date columns, unsupported fields or conflicting scope can block the comparison while ordinary row facts remain visible. Shared pricing, multiple simultaneous rollouts, partial-day activation and more complex suppression policies need separate review. The strict [structured path](outcomes.md) remains available for supported histories beyond the flat adapter.

A matching local approval and original evidence are required for advice. Expired, rolled-back or superseded decisions cannot authorize expansion. The synthetic cases use two adjacent three-day windows and a simulated approval created when the examples are generated. Real implementation must follow approval. These records cannot authenticate an attestation or verify savings. Stop the disposable server with Ctrl+C and keep its database private.
