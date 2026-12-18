# Bring an ordinary bill

[Check an itemized invoice](itemized.md) with quantity, rate, opening balance, payments and disputed credits.

Open [Workspace](http://127.0.0.1:8765/workspace) on a local demo server. **Choose files** or drop them on the workspace. No account, prior plan or API key is needed for a bill. Use de-identified exports. Whole files, including extra fields, go to your local process.

1. Try the fictional [itemized statement](../examples/imports/statement.csv). Two service charges add to $7,940. A $100 credit and $40 tax give $7,880. The subtotal and total check the addition. Follow the biggest line back to the source row with **See what drove the bill**.
2. Try [two cost columns](../examples/imports/columns.csv). The quoted prices add to $8,300. The billed column adds to $7,940 before separate credits and tax. Pick a column, try **Undo**, then inspect the inclusion rules in **How we read this**. This particular file has no statement footer.
3. Add a [deployment, usage or quality report](operational.md). A recorded target alone says nothing about adoption. A newly failing critical check needs investigation even if a different test improved. Use source row numbers to investigate locally. Labels, case IDs and contact details stay out of the new review.
4. Open the result explicitly. While changing it you can replace or remove individual files. Cancel or go Back to recover the active result. To start another month, choose **Change source**. A browser reload closes the session.

## Read a statement

[This fictional workbook](../examples/imports/carryover.xlsx) has an overview, an account statement and a detail sheet. The first answer distinguishes the period from the payment.

![Workspace showing $7,110 in new charges and $7,450 due.](statement-breakdown.png)

| Check | Source | Calculation |
|---|---|---|
| New charges | Sheet 3, rows 4–7, checked against sheet 2, row 3 | $4,800 + $2,400 − $180 credit + $90 tax = $7,110 |
| Unpaid prior amount | Sheet 2, rows 4–5 | $540 opening balance − $200 explicitly applied to it = $340 |
| Due | Sheet 2, row 6 | $7,110 + $340 = $7,450 |

**How we read this** shows coordinates, adjustments, excluded controls and the first ten contributing lines per currency. Larger tables are summarized by category. The largest service line is compared with the services subtotal. An unallocated payment can affect the balance without telling us which period was paid.

Try [the one-cent disagreement](../examples/imports/penny.xlsx). The amount printed on row 6 is $7,450.01. Check it with the issuer. Opening for review never approves payment. If an attachment fails, cancel the change to recover the accepted analysis. When the amount column is unclear, compare both totals, choose **I’m not sure** for guidance or try an answer and **Undo** it.

## Choose the right evidence

| Input | What the preview can establish | Boundary |
|---|---|---|
| Itemized invoice | Signed row total and agreement with supplied summary rows | Agreement is arithmetic. The tool cannot authenticate an invoice, identify an employee or establish completeness. |
| Second statement | Difference for comparable dates, currency, measurement basis and matching supplied scope | Check that filters and contracts truly match. No causal claims. Overlaps, revisions, mixed date grains and offset timestamps stay separate. |
| Project cost or usage | Reported costs, requests, tokens, seats or credits where present | No assumed token price. Counts from separate scopes stay distinct. Reports never increase an attached invoice. |
| [Azure MCA and AWS CUR](export-profiles.md) | Cost in billing currency or unblended cost for recognized exports | Reported costs only. No live connector or claim that every line is AI spend. |
| Deployment, routing and evaluation | Recorded target, measured switches, returns and paired regressions | Reporting a change does not authorize it. An unsupported join leaves separate facts available. |
| [Approved route](operational.md) | Comparison, quality gates and a prospective goal from the existing outcome engine | Requires original terms and an exact saved approval on this machine. No retroactive approval, verified savings or live enforcement. |
| [Daily charges and credits](workspace.md) | Provider split, dates, budget or daily usage | Use the narrow CSV alone to keep the original daily tools. Manual entry and structured JSON remain available. |

**Ordinary table shape.** Include one header and one record per line. Place a recognized header within the first 25 nonblank rows. Prefer a flat table per sheet. A unique supported sheet is selected automatically. Repeated headers must match. Supported two-level headings and selected French, German and Spanish terms are listed in [the header reader](../evidence/headings.py). A separate statement can check one matching invoice, month and currency. A three-column metric summary needs a sole identified invoice with an explicit control month or distinct project partitions. Project tabs need compatible column meanings and distinct line IDs. Read the [matching rules and failure cases](reconciliation.md). For other competing tables choose by number and header row. That choice scopes the result to a single sheet. Unrecognized monetary sections can block a result. A string of labels is never proof of a supplier or an account.

- Use an amount such as Amount, Cost, Line total, Billed cost or Net amount and a currency code such as USD. Amount cents and Amount minor are explicit units. Currency precision is defined in `evidence/charges.py`. Unsupported units, symbols or conflicting currencies can require a corrected export. The ledger uses integer trillionths. Separate currencies never share a sum. The historical comparison engine retains its stricter exact micro-unit boundary.
- Supply signed lines and a line type such as service, subscription, setup, tax, credit, discount, adjustment, subtotal or total. A positive credit prompts a sign question. Use final extended amounts. Unfamiliar explicit entry kinds or provisional status may require clarification. A bare “prior payment” reduces the amount owed without establishing which period it covered. Notes and memos do not supply units or accounting roles. Quantity and unit price do not establish the charge. Separate tax or discount columns can require an export with signed adjustments. A subtotal checks the running sum for its stated scope. A leading total can repeat an identical closing control. Neither is an expense. Separate multi-section or multi-invoice exports. A disagreement blocks settlement.
- Stable line IDs are scoped to the source. Conflicting versions need correction. Matching file bytes count once. A repeated charge with different line IDs counts twice. Without IDs repeated rows can require a better export. Disjoint unbilled extracts can combine only with distinct service dates and line IDs on a common provider, account basis and currency.
- ISO calendar dates are preferred. Slash dates with two valid orders prompt a question. Service dates outrank invoice and posting dates. An explicitly exclusive end is excluded. Generic period ends are inclusive. Month labels represent calendar months. Offset timestamps use the source calendar for display. Comparisons of timestamped exports are withheld. An apparent range never implies a record on every day.
- CSV accepts comma, semicolon or tab, quoted separators, UTF-8 including BOM, UTF-16 with BOM and a Windows-1252 fallback. Use UTF-8 when uncertain. XLSX supports plain cell values, shared strings and common spreadsheet dates. All rows are read, even when hidden. Use plain numbers with explicit unit labels. Custom display scale, currency, percentage and conditional number formats can require a new export. A numeric cell preserves its decimal point. In plain text, 123.456 might mean 123456 or 123.456, even for currencies that commonly use three decimal places. Export a copy with values only if a workbook contains formulas, links or macros. PDFs, images, encrypted files and old XLS files require a tabular export.
- Flat JSON arrays, an object with a rows array and newline-delimited flat objects support metadata. In the JSON view row 1 represents generated keys. Do not include prompt text, credentials or names. A single structured scenario or invoice follows its existing reader. A batch may include the original scenario as supporting evidence instead of using a configured local original.

## What lasts

The new review sends bytes and answers by POST to the loopback dashboard, without filenames. It revalidates each selection and goal on the server. One analysis lives in the tab until cleared, reloaded or expired. A replacement stays provisional until accepted. There are no reusable batch handles. The original archive is opened read-only. This does not change the retention of [existing saved reviews and configured sources](workspace.md).

**Remember this layout** is optional for supported competing amount columns. This version reopens old rules and declines to remember sensitive account or provider scopes, interpreted titles, combined tables and separate unit fields. It stores up to 32 versioned layout digests and canonical amount roles in this browser for this origin. Inputs to the key include approved structural roles, sheet position, currency and signs. It stores no source labels, prices, files or periods. Reordering columns can reuse the rule. New units, unknown fields, recognized scope roles, changed signs or a failing statement check reopen review. Use **Change column**, **Forget this layout** or **Forget all saved layouts** under the source explanation. A rule cannot detect a change that an upstream system conceals behind exactly the same schema. Check each preview.

## Runtime and extension points

No added runtime dependency. Python standard library parsing is restricted to the formats above. Limits include 12 files and 16,000,000 bytes combined, 100,000 records, 128 columns, 2 million cells, 32 million expanded cell characters and 4,096 characters per cell. A workbook has at most 16 sheets, 256 ZIP entries and 64 MB expanded. XML nesting and node counts are bounded. The loopback HTTP server serializes requests. The parser checks a cooperative 20-second deadline. Cancellation prevents a stale reply from replacing the current answer. A disconnected preview stops at the next cooperative checkpoint once the server detects closure. A native decoding operation or a buffered request may still finish. This is a local tool without a hosted service's isolation or hard memory quota.

The pipeline is `tables.read` → `headings.prepare` → `ordinary.review` with `statements` → `charges.summarize` and `operational.assess` → `opportunities.onboard` → the existing archived comparison. For a new cost profile, cite current first-party fields and units, require a full distinguishing signature in `export_profiles.detect`, and return fixed public copy plus zero-based column positions. Document credits, time boundaries, identifiers and what cannot be inferred. Add fictional clean, reordered and misleading fixtures. Test both the signature and exact public result, including disagreements, false positives and privacy. Run `bash scripts/verify.sh` from committed sources.
