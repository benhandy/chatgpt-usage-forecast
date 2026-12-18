import csv
import unittest
from decimal import Decimal
from pathlib import Path

from evidence.export_profiles import detect


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples' / 'imports'
AZURE = ['date', 'chargeType', 'billingCurrency', 'costInBillingCurrency',
         'costInPricingCurrency', 'pricingCurrency']
AWS = ['identity/LineItemId', 'lineItem/LineItemType', 'lineItem/UsageStartDate',
       'lineItem/UsageEndDate', 'lineItem/CurrencyCode', 'lineItem/UnblendedCost']


class ExportProfiles(unittest.TestCase):
    def test_reported_amounts_and_dates_in_fictional_extracts(self):
        for provider, currency, expected, dates, kinds in (
            ('Azure', 'EUR', '45.00', 'date', 'chargeType'),
            ('AWS', 'USD', '45.20', 'lineItem/UsageStartDate', 'lineItem/LineItemType'),
        ):
            with self.subTest(provider=provider), (EXAMPLES / f'{provider.lower()}.csv').open(
                    encoding='utf-8', newline='') as source:
                headers, *rows = csv.reader(source)
                profile = detect(headers)
                self.assertEqual(profile['provider'], provider)
                self.assertIsNone(profile['id'])
                self.assertEqual(headers[profile['date']], dates)
                self.assertEqual(headers[profile['kind']], kinds)
                self.assertEqual({row[profile['currency']] for row in rows}, {currency})
                self.assertEqual(sum(Decimal(row[profile['amount']]) for row in rows),
                                 Decimal(expected))

    def test_extra_fields_and_reordering_keep_the_basis_and_hide_private_labels(self):
        for headers in (AZURE, AWS):
            profile = detect(headers)
            extra = ['private-123', 'lineItem/NetUnblendedCost' if headers == AWS else 'costInUsd']
            for offset in range(len(headers)):
                rotated = headers[offset:] + extra + headers[:offset]
                match = detect(rotated)
                self.assertNotIn('private-123', repr(match))
                for role in ('date', 'amount', 'currency', 'kind'):
                    self.assertEqual(rotated[match[role]], headers[profile[role]])

    def test_old_mca_currency_pair(self):
        headers = ['Date', 'ChargeType', 'BillingCurrencyCode', 'PricingCurrencyCode',
                   'CostInBillingCurrency', 'CostInPricingCurrency']
        self.assertEqual(detect(headers)['currency'], 2)
        self.assertIsNone(detect(headers + ['billingCurrency']))

    def test_incomplete_deceptive_or_multiple_signatures_do_not_match(self):
        for headers in (AZURE, AWS):
            for i in range(len(headers)):
                self.assertIsNone(detect(headers[:i] + headers[i+1:]))
                self.assertIsNone(detect(headers + [headers[i]]))
                self.assertIsNone(detect(headers + [headers[i].upper()]))
        self.assertIsNone(detect(AZURE + AWS))
        self.assertIsNone(detect([field.replace('/', '_') for field in AWS]))
        self.assertIsNone(detect(AWS[:-1] + ['lineItem/NetUnblendedCost']))
        self.assertIsNone(detect(AZURE[:3] + ['costInUsd'] + AZURE[4:]))
        self.assertIsNone(detect(AZURE[:3] + ['costInBillingCurrency\u200b'] + AZURE[4:]))
        self.assertIsNone(detect(AZURE + ['billingCurrencyCode']))


class Projections(unittest.TestCase):
    def test_payg_corroborates_but_never_replaces_reported_cost(self):
        from evidence.ordinary import review
        columns = AZURE[:4] + ['paygCostInBillingCurrency','invoiceId','meterName','quantity']
        data = ','.join(columns)+'\n2026-04-01,Usage,EUR,7,9,ABC,A,1'
        result = review([data.encode()])[0]
        self.assertEqual(result['total'],'7')
        self.assertIn('reported cost',result['caption'])
        self.assertFalse(result['reconciled'])
        self.assertIsNone(detect(columns[:-1]))
        self.assertIsNone(detect(columns+AWS))
