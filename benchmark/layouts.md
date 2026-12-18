# Synthetic document designs

The main renderer has four independent document designs for each of twelve economic families. Designs 0–11 and 12–23 are for development, 24–35 for evaluation and 36–47 for confirmation. The custodian adds design 48 independently. The complete inventory of field roles, transport and conventions is the `LAYOUTS` table in [layouts.py](layouts.py). Each row of the following table reads across those four cohorts.

| Business use | Development A | Development B | Evaluation | Confirmation |
|---|---|---|---|---|
| Invoices | Line register | Wrapped page breaks | French invoice | Summary plus pages |
| Accounts payable | Posting ledger | Voucher workbook | Timestamped batch | Spanish purchase journal |
| Reseller | Partner statement | Chargeback objects | Banded closing workbook | Partitioned stubs |
| Cloud | Azure projection | AWS projection | Resource tabs | Zone allocation stream |
| Model costs | Meter stream | Model by project | Request feed | Two-level meter statement |
| Subscriptions | Licence roster | Department bands | Wide roster | Seat events |
| Prepaid | Wallet objects | Unicode draw report | Banded draw ledger | Multiline consumption |
| Commitments | Rate workbook | Reservation stream | German capacity entries | Allocation tabs |
| Credits | Trailing signs | Adjustment advice | Refund events | Two-tier credit note |
| Amendments | Replacement notice | Version objects | Correction pages | Rebill pages and repeated control |
| Multiple entities | Subsidiary tabs | Group sections | Banded journal | Division objects |
| Consolidation | Separate closing summary | Grouped headings | Cost center recap | Regional bands |

Each design has 25 independent generated bills. All reuse a small set of economic situations and rendering primitives. These are synthetic design families, not 48 unrelated production systems. The normalized signature drops field order, display case, language, file names, BOM and all cell values. There are common field names, accounting primitives and recurring scenarios across partitions. Customer names and reference vocabulary are partitioned. A design may omit controls, switch unit evidence or add fields necessary to represent an alternate scenario.

Coordinates use one-based logical CSV/TSV records, worksheet rows, array objects or JSON Lines records. Wrapped text stays within its logical record. Follow the line key to the ledger for amount, alternatives, date and project. For dual cost columns the designated value field applies only after the owner answers. An unsafe case maps the intended pre-corruption rows for auditing only. Quarantined envelopes include damaged ZIP directories, incomplete JSON and corrupt text. The plans attached to selected line sums show no achieved rollout. Most documents carry an unrelated generated note. The two provider projections omit that note to preserve their field contracts.

## Provider projections

Checked against public first-party documentation on 2026-12-18. These are fictional field selections with synthetic identifiers, not official full files, credentials, live accounts or statements. Only reported costs for usage are represented. A deceptively similar estimate omits its currency and the independent price field and changes the cost heading. It cannot support a settled answer.

* The [Microsoft MCA cost and usage schema](https://learn.microsoft.com/en-us/azure/cost-management-billing/dataset-schema/cost-usage-details-mca) specifies version 2026-10-01 for exports. The projection uses invoiceId, billingAccountName, date, meterName, subscriptionName, resourceGroupName, quantity and chargeType with usage rows. costInBillingCurrency uses billingCurrency and precedes credits and taxes. paygCostInBillingCurrency is a comparison amount. Different dataset versions and portal downloads can have different fields.
* The [legacy AWS CUR line item dictionary](https://docs.aws.amazon.com/cur/latest/userguide/Lineitem-columns.html) defines lineItem/UnblendedCost, CurrencyCode, UnblendedRate and UsageAmount under the lineItem prefix. The projection uses one usage unit, inclusive UTC start and exclusive end, product code, account, type and description. It also includes [bill/InvoiceId](https://docs.aws.amazon.com/cur/latest/userguide/billing-columns.html) and [identity/LineItemId](https://docs.aws.amazon.com/cur/latest/userguide/identity-columns.html). The latter need not persist across reports. This selection makes no claims about amortized cost, net after discounts, full invoice coverage or CUR 2.0.
