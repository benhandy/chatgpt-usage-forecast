# One bill, many sheets

[Download the fictional workbook](../examples/imports/departments.xlsx) and open it in Workspace. Support used $124.60. Operations used $81.98 and received a $6.58 credit. **The new spend is $200. The amount to pay is $215.** A prior $34 balance less $19 already applied explains the difference.

Open **How we read this**. Both project sheets use the same account and invoice with distinct line IDs. The columns run in opposite directions. The service dates put both charges in May. The statement carries no period. Its printed $200 and $215 are independent checks. Neither enters the sum.

## The decision rules

1. [Decode and bound the input](../evidence/tables.py). Read every row, including hidden cells. Keep numeric storage distinct from text. Count implied JSON cells across the whole request. Reject formulas, external links and unsupported display scales. Local processing still requires a trusted device.
2. [Find the table](../evidence/headings.py) and [identify the sections](../evidence/statements.py). Use explicit invoice keys with intact leading zeros and consistent currency. Check account, entity, revision, period and dimensions where present. Invoice ID and invoice number are different keys. A match in dollars supplies no identity evidence.
3. Join compatible disjoint projects as a whole. A signed credit memo can accompany identified detail with the same compatible schema and distinct IDs. A separately numbered memo referencing a different invoice needs review. A monthless summary requires one compatible invoice and complete service evidence for one month. Billing periods alone can match explicit billing periods on both tables. They cannot prove a deployment window. In the legacy three-column workbook check, require an identified invoice plus a stated month or disjoint project partitions. Label that check explicitly and never use it to choose a detail scale.
4. [Parse the amounts](../evidence/charges.py) as signed integer trillionths. Check both separator readings against the complete column. A machine number fixes its own value. If a printed check would change along with the detail, agreement may establish nothing about scale. Only independent evidence can break the tie. Prices, signed line amounts, balances and quantities have different jobs.
5. Check scoped subtotals, current charges and then the payable equation. A printed check bound to one account throughout one invoice can cover the invoice. A control naming a particular project stays local. Surface the narrowest failed check even when other errors cancel it. A manual answer cannot erase a discrepancy. [Workspace](../web/inbox/intake.js) can show the disputed result for review. It cannot authorize a payment.
6. Keep independent bills separate. When a section cannot be read safely, open the evidence disclosure for supported local amounts. Some conflicts block the entire workbook. Source notes show row coordinates, category totals, exclusions and the first ten contributing rows per currency. A summary alone cannot establish usage, quality or savings.

**A thousandfold difference.** A text value of 38.466 could mean 38 dinars and 466 fils or 38,466 dinars. Workspace asks about the amount column and the separator separately when both matter. Undo reverses one decision. Original files stay unchanged. A saved rule retains only an opted-in structural column mapping. It expires when the schema version changes. Even an unchanged format can conceal a business definition change. Always review the result.

## What failed and what improved

Each study had a separate renderer, precommitted inventory, independent ledger and 600 primary synthetic documents. Each repeated 25 scenario classes across 24 designs. The three studies share accounting patterns and serialization helpers. They cannot estimate accuracy on customer data. The custodians used separate agent contexts on a shared filesystem. Isolation was procedural.

| Answerable documents | Starting revision 1409fce | First attempt | Final regression replay |
|---|---:|---:|---:|
| [Study 1](../benchmark/reconciliation/study1/protocol.md) | 144/456 | 144/456 at e07fa82 | 424/456 |
| [Study 2](../benchmark/reconciliation/study2/protocol.md) | 51/456 | 72/456 at 0ddc928 | 335/456 |
| [Study 3](../benchmark/reconciliation/study3/protocol.md) | 102/456 | 456/456 at 4fbe89f | 456/456 |

The first attempt gained no complete decisions. A recurring account was treated as a subgroup, and ordinary memo columns blocked valid summaries. The second revealed five unsafe answers in both versions. Two exports repeated line numbers. Three had conflicting billing months. We fixed the period and identity checks, kept every failure and commissioned another independent set. Study 3 was unseen at the 4fbe89f freeze. The other two had already been disclosed. All three now count as regression tests.

Independent review of the first source archive found additional cases outside the studies. Unrecognized fees on a separate tab, conflicts above the header, a billing start presented as a service date, and inconsistent company or account metadata could all make a result look more certain than the evidence justified. Release guards at 2dc2918 narrow those cases. They can also require separating a benign numeric tab before import. The final replay retained the study counts. Treat a legacy workbook control lacking its own invoice ID as a check within that workbook. It cannot independently authenticate the issuer or invoice.

| Final parser | Automatic | One answer | Two answers | Exact signed gaps | Safe caution cases |
|---|---:|---:|---:|---:|---:|
| Study 1 | 282/312 | 94/96 | 48/48 | 64/72 | 144/144 |
| Study 2 | 205/312 | 84/96 | 46/48 | 45/72 | 144/144 |
| Study 3 | 312/312 | 96/96 | 48/48 | 72/72 | 144/144 |

**Study 2 remains the warning.** Many physically plausible exports use different identifier namespaces across tabs. Guessing that invoice number and invoice ID are interchangeable could join the wrong customer. Even a correct sum falls short if the display lacks the right period or evidence of billing. Observed safety is limited to the checks run. No financial safety guarantee follows from these samples.

Study 3 achieved the automatic and one-question targets and verified 130/130 answerable multi-sheet cases. The frozen scorer found complete source trails for 449/456. The 26 remaining contributions across seven cases were labeled “fixed” for subscriptions. A separate source check matched every one. There were 192 owner selections on the first month and 192 on the next. None qualified for safe automatic reuse. Repeated effort remains a limitation.

On the older 1,825 documents the first 1,225 improved from 762 to 778 of 873 answerable. The next 600 improved from 352 to 387 of 408. The original 56 misses fell to 21, short of the goal of five. Automatic coverage reached 295/312 and one-question recovery stayed at 92/96. Of nine previously undiagnosed discrepancies, six gained a signed diagnosis. The 21 strict misses all involved ambiguous KWD notation. Supplying the correct convention recovered the reference amounts in a separate test. Four also required a column decision. No extra answer was credited to the original score.

## Reproduction

Run `bash scripts/check_reconciliation.sh` in a Git checkout with the starting commit available. The script works offline with Python 3.13, Git and tar. It regenerates 1,800 documents and 432 supplemental months, checks the original byte commitments and writes paired JSON, case ledgers and scorecards. Each study includes 144 caution cases. Follow-ups are separate. Read the [reproduction guide](../benchmark/reconciliation/README.md) for source archives. Use `bash scripts/verify.sh` for the regular application, financial and browser suites. See [ordinary imports](ordinary.md) for limits and privacy.
## Time to a correct answer

Local comparison of 1409fce and 4fbe89f before the independent review guards, on one Mac with Python 3.13.2 and Chromium 159.0.8154.6. Each input has 20 sequential pairs per path, alternating order. Numbers are median / nearest-rank p95 in milliseconds. Each parser trial starts a fresh process, times a review, then repeats it in that process. Browser trials use a fresh 390 px page with a running server. Timing starts at file change and ends on the second animation frame with the expected, visible amount and an enabled action. Frame timing approximates paint. It cannot measure a physical display.

| Input | Cold parser before | Cold parser after | Browser before | Browser after |
|---|---:|---:|---:|---:|
| 8 | 1.81 / 1.96 | 1.73 / 1.89 | 30 / 35 | 30 / 38 |
| bill.xlsx | 5.02 / 5.44 | 5.21 / 5.52 | 29 / 37 | 29 / 35 |
| 25000 | 746.04 / 814.75 | 137.61 / 160.54 | 788 / 815 | 189 / 240 |
| 100000 | 2978.7 / 3170.02 | 537.82 / 573.12 | 3078.5 / 3114 | 664.5 / 688 |

The 100,000-row browser median improved **4.63×**. The candidate was faster in 20/20 pairs. The 10× stretch target was missed. The cold parser went from 2979 to 538 ms. Maximum process RSS across these parser runs fell from 236.1 to 119.1 MiB (49.6% lower). Browser memory was not measured. All 160 browser previews passed. The longest observed frame gaps on the large file were 146 ms before and 139 ms after.

The large CSV repeats service lines with unique IDs. Every source cell and identifier is checked. A bounded dictionary retains validated strings, and repeated eligible charges can share an exact integer calculation. Any exceptional row forces the general path. Do not extrapolate this speedup to highly varied ledgers, compressed workbooks, disputes or unanswered questions. A native decoder can finish its current operation before the server detects a disconnect. The server still processes requests serially.
