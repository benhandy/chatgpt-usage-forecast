# Independent post-repair confirmation

Run offline with Python 3.10+ from a trusted application checkout. Keep the parent benchmark intact. The baseline directory is a separate extraction of the release pinned in the [original instructions](../README.md).

```sh
workdir="$(mktemp -d)"
mkdir "$workdir/base"
git archive 3ddcc945c8b244e660688edc05baa6eaa5859755 | tar -xf - -C "$workdir/base"
python3 -B benchmark/reseal/run_reseal.py --verify
python3 -B benchmark/reseal/run_reseal.py --source . --compare "$workdir/base" --output "$workdir/confirmation.json"
```

Omit the comparison argument to run the candidate and naive reference alone. Use `--case reseal-60-00 --verify --export "$workdir/example"` to inspect one raw input and its expected result without invoking either application. Use `--smoke --strict` for a small regression check. Keep all generated inputs and result files outside the repository. Raw exports contain fictional privacy probes and some intentionally damaged envelopes. Avoid opening them in office software.

[Protocol](protocol.md) and [commitment](commitment.json) pin the population, methodology, seed digest and parent dependencies. [Freeze](freeze.json) records exact source digests, counts and the ordered semantic case digest. Each run verifies parent files, all prior corpus certificates, disjointness and source coordinates before selection. The only changes to the original runner at runtime are the partition name and the validated bundle provider. There is no separate scoring implementation. The parent finance rules, score, adapters, reporting, source hashes and redaction remain in force.

## Inventory

Each row represents two designs and 50 independent statements. The base fields, conventions and scenarios are explicit in [designs.py](designs.py). Some designs share many role names with earlier ones. The field-set check ignores formatting, transport and order, but distinct combinations alone cannot guarantee conceptual independence. Related conventions and the common ledger limit generalization.

| Family | Design 1 | Design 2 |
|---|---|---|
| Invoice | 60 work orders, CSV | 72 paged consulting, XLSX |
| Payables | 61 voucher register, XLSX | 73 purchase orders, TSV |
| Reseller | 62 dealer sales, TSV | 74 marketplace settlements, CSV |
| Cloud | 63 timed instance hours, JSON Lines | 75 storage subscriptions and directory, XLSX |
| Usage cost | 64 batch inference, CSV | 76 endpoint activity, JSON |
| Subscription | 65 seat assignments and directory, XLSX | 77 renewals, CSV |
| Prepaid | 66 drawdown journal, TSV | 78 project tabs, XLSX |
| Commitment | 67 capacity agreements, CSV | 79 pool utilization, TSV |
| Credit memo | 68 customer returns, CSV | 80 product credit advice, XLSX |
| Amendment | 69 amended vouchers, XLSX | 81 reissued charges, CSV |
| Multi-entity | 70 company postings, CSV | 82 corporate accounts, XLSX |
| Consolidated | 71 department allocation, XLSX | 83 shared service billing, CSV |

CSV and TSV coordinates use one-based logical records including metadata and repeated headers. JSON and JSON Lines use one-based object indices. XLSX rows and all columns start at one. Ledger indices start at zero. The coordinates give selected and alternative fields, currency or unit evidence, statement keys and intended actions. Owner-selected columns and scales apply only after the required question. A damaged source maps the rows before truncation. The generator's private diagnostic amounts for usage, payments, incomplete and incompatible documents cannot justify a current bill.

This is a synthetic comparison of the preview contract, separate from the first evaluation and confirmation. Once disclosed it is available for regression testing only. Independent browser checks and the release gates in the parent protocol still apply.
