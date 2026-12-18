"""Identify documented cost report columns. Row and unit checks belong to intake."""

# Order is date, reported amount, currency, kind, then corroborating fields.
# Keep punctuation and case. Flattening "/" would accept unrelated schemas.
_MCA = ('date', 'costInBillingCurrency', 'billingCurrency', 'chargeType',
        'pricingCurrency', 'costInPricingCurrency')
_MCA_PAYG = _MCA[:4] + ('paygCostInBillingCurrency', 'invoiceId', 'meterName', 'quantity')
_MCA_2019 = ('Date', 'CostInBillingCurrency', 'BillingCurrencyCode', 'ChargeType',
             'PricingCurrencyCode', 'CostInPricingCurrency')
_CUR = ('lineItem/UsageStartDate', 'lineItem/UnblendedCost', 'lineItem/CurrencyCode',
        'lineItem/LineItemType', 'identity/LineItemId', 'lineItem/UsageEndDate')


def detect(headers: list[str]) -> dict | None:
    """Return one exact signature with zero-based positions and fixed public copy."""
    columns = {header: i for i, header in enumerate(headers)}
    folded = {header.strip().casefold() for header in headers}
    if len(folded) != len(headers):
        return None
    matches = [fields for fields in (_MCA, _MCA_2019, _CUR)
               if all(field in columns for field in fields)]
    if _MCA not in matches and set(_MCA_PAYG) <= columns.keys():
        matches.append(_MCA_PAYG)
    if len(matches) != 1:
        return None
    fields = matches[0]
    if fields == _CUR:
        provider = 'AWS'
        name = 'AWS CUR · unblended cost'
        basis = 'Unblended cost by usage start. Discounts and report updates can change the invoice.'
    else:
        if {'billingcurrency', 'billingcurrencycode'} <= folded:
            return None
        provider = 'Azure'
        name = 'Azure MCA · cost before credits and tax'
        basis = 'Reported in billing currency. The export may spread purchases over time.'
    date, amount, currency, kind = (columns[field] for field in fields[:4])
    # MCA's invoice ID repeats. AWS line IDs are unique only within a partition.
    return dict(name=name, date=date, amount=amount, currency=currency, kind=kind,
                id=None, provider=provider, basis=basis)
