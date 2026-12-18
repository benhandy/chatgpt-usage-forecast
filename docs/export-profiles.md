# What a cost report can establish

First-party sources checked on 2026-12-18. These are offline column matches. Anyone can copy a header. A match identifies a layout and a cost basis, without authenticating the issuer, verifying the account, proving complete coverage or isolating AI spend. Use a report scoped to the services you want to review. Use one version at a time.

## Which file to choose

1. **To check a bill**, start with an itemized invoice export with currency, signed charges, adjustments and a separate statement total. A cloud report with an invoice ID alone cannot establish the amount due.
2. **To examine reported cloud costs**, use one of the CSV layouts below. Both have published column definitions. Use the signed amount as supplied in major currency units. Other prices and quantities are separate measures. Never add these rows to an invoice covering the same activity.
3. **To investigate model or project activity**, dashboard downloads are useful candidates for generic import. The help pages below establish export options but do not specify a stable, complete CSV header and unit contract. Exact named CSV support for those dashboards remains unverified.
4. **To explain a rollout**, add operational records. For example, a [GitHub deployment](https://docs.github.com/en/rest/deployments/deployments) identifies a revision and environment. Its [status](https://docs.github.com/en/rest/deployments/statuses) can establish recorded success at a timestamp. Those fields cannot establish effective routing time, model share or measured traffic. Use a scoped change ledger and independent counts. Raw GitHub payloads can include identities and URLs and have no named profile here.

## Named cost report layouts

The [detector](../evidence/export_profiles.py) requires each listed field once with exact spelling and punctuation. Column order and unrelated extra fields may vary. Duplicate names, incomplete signatures and multiple matching layouts receive no named profile. The examples are small, fictional extracts of documented fields. They are neither complete vendor downloads nor observations of actual prices.

**Azure MCA** uses Microsoft's [cost and usage details schema](https://learn.microsoft.com/en-us/azure/cost-management-billing/dataset-schema/cost-usage-details-mca). The 2023-12-01-preview and 2026-10-01 versions share these fields.

| Role | Current | 2019-10-01 |
|---|---|---|
| Usage or purchase day | `date` | `Date` |
| Charge type | `chargeType` | `ChargeType` |
| Currency | `billingCurrency` | `BillingCurrencyCode` |
| Amount before credits and tax | `costInBillingCurrency` | `CostInBillingCurrency` |
| Pricing fields used only for recognition | `pricingCurrency`, `costInPricingCurrency` | `PricingCurrencyCode`, `CostInPricingCurrency` |

The reader also accepts the current first four fields with all of `paygCostInBillingCurrency`, `invoiceId`, `meterName` and `quantity` when the pricing-currency pair is absent. The billing-currency cost remains the measure. The pay-as-you-go field is a comparison price. The test fixture exercises a projection of the published schema.

The day gives no instant or period end. An invoice ID can repeat. The [export settings](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-export-acm-data) determine whether purchases are recorded up front or amortized. The selected columns alone cannot verify that choice. In [azure.csv](../examples/imports/azure.csv), EUR 18 + 27 gives **EUR 45**. USD 50 is another currency view and EUR 58.50 is the pay-as-you-go comparison. Meter quantities can use [blocks of units](https://github.com/microsoft/finops-toolkit/blob/dev/docs-mslearn/toolkit/open-data.md). The public demo described there uses an Enterprise Agreement, so it does not validate MCA.

**AWS legacy Cost and Usage Report (CUR)** uses the slash-delimited [line item fields](https://docs.aws.amazon.com/cur/latest/userguide/Lineitem-columns.html) and [identity fields](https://docs.aws.amazon.com/cur/latest/userguide/identity-columns.html). Use a decompressed CSV. CUR 2.0, Parquet and manifest files have no named profile here.

| Required field | Interpretation |
|---|---|
| `lineItem/UsageStartDate`, `lineItem/UsageEndDate` | UTC interval with inclusive start and exclusive end. The profile labels rows by start. A monthly row remains a single amount. |
| `lineItem/UnblendedCost`, `lineItem/CurrencyCode` | Reported unblended cost and currency. Blended cost is a separate allocation. Net unblended cost can differ after discounts. |
| `lineItem/LineItemType` | Distinguishes usage, fees, credits, tax and other line types. |
| `identity/LineItemId` | Recognition only. Unique within a partition and unstable across reports. |

[AWS deliveries](https://docs.aws.amazon.com/cur/latest/userguide/what-is-cur.html) can span files and include cumulative revisions and later credits. A single partition may omit offsets. In [aws.csv](../examples/imports/aws.csv), USD 12.60 + 33.60 less a USD 1 credit gives **USD 45.20**. Usage quantities alone do not identify request or token counts.

## Dashboard downloads and API projections

- [OpenAI dashboard](https://help.openai.com/en/articles/20001072) exports cost or activity by filters. Daily cost by line item gives a UTC consumption breakdown. Check project selection and month-to-date coverage. The separate [Costs API](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs) returns daily buckets with Unix seconds, start inclusive and end exclusive. The existing offline reader uses project-level `amount.value` in USD and matching usage observations.
- [Claude Console](https://support.claude.com/en/articles/9534590-cost-and-usage-reporting-in-the-claude-console) offers cost and usage CSVs by workspace and model. The [Analytics API](https://platform.claude.com/docs/en/manage-claude/usage-cost-analytics-api) separately reports `cost.amount` in **fractional USD cents** after discounts and before credits. UTC buckets include the start and exclude the end. Empty buckets may be absent, recent data can lag and commitment fees may be separate. Never apply the API scale to an unidentified CSV amount.
- The [offline projections](../evidence/providers.py) require selected, redacted metadata and complete matching daily evidence. They do not consume arbitrary response bodies. No dashboard login, API access, customer files or third-party sample rows were used to build these profiles.

## Adding a profile

Link a dated first-party schema. Identify the exact amount, unit, sign, kind, currency, interval and scope of line IDs. Return only fixed labels and column positions. Keep row validation, arithmetic and overlap checks in the shared reader. Test a fictional example with competing values, shuffled columns, missing fields, duplicate names, mixed layouts and a changed unit. Verify the result through intake before claiming support.

### Selected Azure comparison fields

Checked 2026-12-18 against the [MCA field dictionary](https://learn.microsoft.com/en-us/azure/cost-management-billing/dataset-schema/cost-usage-details-mca). A second projection can use `date`, `chargeType`, `billingCurrency`, `costInBillingCurrency`, `paygCostInBillingCurrency`, `invoiceId`, `meterName` and `quantity` together. The amount in billing currency remains the reported cost. The pay-as-you-go figure describes a comparison price. It never adds to the cost. These are tested field selections, with no authenticated provider connection or validation on customer records.
