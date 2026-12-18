# Check an itemized invoice

In Workspace, choose the [fictional compute bill](../examples/imports/compute.csv).
Its two extensions total USD 4.30. The USD 1.20 credit is disputed and included once.
A prior USD 10 and USD 2 payment leave a printed balance of USD 12.30.
Open **How we read this** to trace the signed lines. Confirm the disputed credit
with the issuer before using the balance. Opening a review never approves payment.

Try [two fictional bills](../examples/imports/linked.csv) in the same export.
Choose the first to check USD 6.00 less a USD 1.00 discount. Undo and choose
the second to review USD 8.00. The amounts are never added together.

## From source to decision

```text
Local file → bounded decoder → candidate table or record roles
                                      ↓
     private Document with source locations and signed line references
                                      ↓
       check scope → check extensions → check adjustments → check payable
                                      ↓
      source-backed review  /  one question  /  hold and request evidence
```

The ordinary reader retains its dated ledger, export profile and crosswalk
paths. The browser routes by filename and a bounded prefix. A label late in
a nested JSON file can be missed. For itemized statements, regions.py tests
heading combinations, control positions and vertical tables. structured_bill.py
walks recognized envelopes and record streams. For example, a total inside an
item can be an extension while a total inside a summary checks the adjusted
invoice. Unknown financial roles stop the review. A matching sum cannot
turn a reference into an invoice ID.

Settlement checks quantity × unit rate divided by the printed price basis
(1, 1000 or 1000000). When both quantity and price are absent, only the
printed amounts can be summed. The interface calls out this limitation.
Printed controls never add spend. The charge equation uses the line subtotal
plus signed tax, nonnegative shipping and signed promotional credit, less
the discount magnitude. Adjustments require a printed invoice total.
Credit-like descriptions are conservative checks that can also stop legitimate
purchases. Use explicit signed entries and distinct line IDs for repeat charges.

A statement adds the opening balance and subtracts payments. An invoice with
neither field can establish only that printed due matches current charges.
It establishes no account history. With just one field missing, the ordinary
review may explain verified charges while withholding the balance. These
findings carry no numeric analysis fields. A contradiction requires a
corrected source. No result authorizes payment or verifies external accuracy.

Amounts use integer trillionths. A typed worksheet number below that
resolution may end one final digit from a two-place amount at 16 significant
digits. This narrow storage convention is a disclosed inference. Each
conversion appears beside its original value. It excludes quantities, typed
JSON decimals and text. A unit-rate conversion must change its extension by
less than a trillionth. At 12 or fewer decimal places even a one-unit
difference stops reconciliation. No general balancing tolerance applies.

## Scope and privacy

An additional detail sheet must repeat the same invoice key. Payment
schedules with unique receipt IDs and dates corroborate one payment total.
Repeated controls on a supported flat invoice-only JSON register must agree
on names, values and types. No payment is subtracted twice. The original
single-purpose worksheet path still allows complementary unkeyed detail
and settlement sections. Review the original source to verify ownership.

When two decimal conventions fit, check a known price before choosing.
For up to six clearly separated, complete bills with distinct invoice and
account IDs, select the starting sheet and row. The choice is bound to the
file. Undo or replace the file to discard it. Keep ambiguous accounts and
multiple supplier statements in separate exports. The new path saves no
document layouts and calls no model. Existing opt-in cost-column preferences
remain separate. Worksheet formulas are never evaluated. PDFs, scanned
documents, arbitrary formats and missing pages require further review.
Evidence lists the first 100 line calculations and receipt locations.
All recognized items participate in the checks.

The [agent boundary](connected-review.md) additionally requires proven service
dates in scope. Use Service start and Service end inclusive in YYYY-MM-DD format.
Issue and due dates alone do not establish coverage. A connected review can ask
for more evidence or direct an operator to Workspace. Avoid personal information
in uploads. Only submit de-identified files to your trusted local process.

## Reproduce locally

Run the following commands from the repository root with Python 3.11 or newer.

```sh
python3 -B -m unittest discover -s tests -p '*folio*.py'
python3 -B -m unittest discover -s tests -p 'test_regions.py'
python3 -B -m unittest discover -s tests -p 'test_adaptive*.py'
python3 -B -m unittest discover -s tests -p test_linked.py
python3 dashboard.py --demo
```

The connected test uses a disposable local policy, CLI, stdio MCP and a
one-use handoff. It makes no provider request. Synthetic successes cannot
estimate accuracy for a customer or establish authorization to pay.

## Structured records

For supported JSON and JSON Lines, the reader can follow explicit parent
references, reconstruct labeled column tables and verify out-of-order events.
A catalog join needs an exact one-to-one match among prices, metered quantities
and charges. A missing, duplicate or unmatched item stops the calculation.
Numbered pages need one sequence, a header on the first page, a common
invoice ID and a summary on the last page. A missing page with no surviving
evidence of its existence cannot be detected.

An included dispute needs a signed reference or an explicit, supported
inclusion statement tied to one identifiable line. Conflicting flags stop
the review. Arbitrary text, paid status and issuer intent cannot be verified
by this reader. When in doubt, compare the original document with the checks.

Run the additional offline tests with these commands.

```sh
for suite in bill_events item_links record_tables; do
  python3 -B -m unittest discover -s tests -p "test_${suite}.py"
done
```

### Posted registers

A single table can repeat one invoice, account, monthly period and currency
across service rows and closing controls. Include the team on service rows,
both quantity and rate when supplied, and consistent line identifiers if
using a line ID column. Signed payments reduce the balance. When no account
movements are shown the item sum can check a printed invoice total, but
cannot establish an outstanding account balance. On ordinary charge lists
without a separate subtotal or account evidence, a printed balance stays
unverified even when it matches the lines. Consumers must keep printedDue
separate from due and inspect the scope and reconciliation status.

### Applied payments and credits

In itemized tables, **Payment applied to this invoice** and **Credit applied
to this invoice** are positive deductions from current charges. A printed
amount due must confirm the result. This checks only the invoice, without
inferring an opening balance. Generic **Paid** or **Payment received** still
needs account history. Do not mix the two scopes. **Credit applied to
account** requires both opening balance and payments. A separate credit
alongside a negative item, discount or promotional credit needs review.
A receipt schedule corroborates a payment and is never subtracted again.

**Subtotal before tax** and **Total including tax** require a separate
tax amount and printed total. The new controls reject mixed item and
summary tax evidence. They do not infer tax rates or allocate account
payments. These labels apply to itemized tables, not arbitrary JSON events.
