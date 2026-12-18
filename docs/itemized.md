# Check an itemized invoice

In Workspace, choose the [fictional compute bill](../examples/imports/compute.csv).
Its two extensions total USD 4.30. The USD 1.20 credit is disputed and included once.
A prior USD 10 and USD 2 payment leave a printed balance of USD 12.30.
Open **How we read this** to trace the signed lines. Confirm the disputed credit
with the issuer before using the balance. Opening a review never approves payment.

## Evidence and limits

The ordinary reader retains the existing dated ledger, export profiles and
crosswalk path. For supported itemized statements, regions.py reads bounded
tables and structured_bill.py walks labeled JSON records. They supply the same
private evidence object to settlement.py. Printed controls check the charges
and add no spend. An opening balance and a positive payment magnitude must be
explicit, even when zero. The reader checks each quantity times its unit rate
against the extension, then checks subtotal and balance using integer trillionths.
The basis column can specify 1, 1000 or 1000000. Explicit signed rows can include
credits, allowances, discounts or tax. No guessed rounding or tax calculations.

Keep a single invoice in one file. Use unique identifiers and explicit roles.
A separate sheet may supply an unambiguous component. Repeated detail sheets,
unknown financial records and unresolved references can require a clearer export.
The reader cannot establish whether the issuer omitted activity. The first 100
line equations are shown. All recognized lines participate in the check.
This check does not cover every ordinary ledger, locale, PDF or document layout.

When both decimal conventions fit, compare a known unit price with the two
readings. Undo restores the question. A contradiction requires a corrected
source. Replacing a file drops its previous answer.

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
python3 dashboard.py --demo
```

The connected test uses a disposable local policy, CLI, stdio MCP and a
one-use handoff. It makes no provider request. Synthetic successes cannot
estimate accuracy for a customer or establish authorization to pay.
