"""Synthetic invalid imports must explain how to retry without reflecting any file content."""
import json
import unittest
from unittest.mock import patch

from opportunities.fixtures import demo
from opportunities.upload import Uploads

PRIVATE = 'fictional-private-marker'


class ImportFeedback(unittest.TestCase):
    def setUp(self):
        self.files = Uploads()
        self.scenario = demo()
        self.spend = self.scenario['evidence']

    def reject(self, value, expected):
        raw = value if isinstance(value, str) else json.dumps(value)
        with self.assertRaises(ValueError) as error:
            self.files.preflight(raw)
        self.assertNotIn(PRIVATE, str(error.exception))
        self.assertRegex(error.exception.hint, expected)
        self.assertNotIn(PRIVATE, error.exception.hint)
        self.assertFalse(self.files.pending)

    def test_parse_errors_and_wrong_file(self):
        self.reject('', 'empty')
        self.reject('[' * 16_000_001, '16 MB')
        self.reject('{"value": NaN}', 'JSON numbers')
        self.reject('{"'+PRIVATE+'":\n]', 'line 2, column 1')
        self.reject('{"'+PRIVATE+'":1,"'+PRIVATE+'":2}', 'duplicate')
        self.reject({PRIVATE: PRIVATE}, 'spend-1')
        self.reject({'schema': 'follow-1', PRIVATE: PRIVATE}, 'Check the next bill')
        self.reject({'schema': 'spend-1', PRIVATE: PRIVATE}, 'incomplete')

    def test_header_and_dates(self):
        self.reject(dict(self.spend, currency=PRIVATE), 'currency')
        self.reject({k: v for k, v in self.spend.items() if k != 'currency'}, 'Missing currency')
        self.reject(dict(self.spend, revision=-1), 'revision')
        self.reject(dict(self.spend, start=PRIVATE), 'YYYY-MM-DD')
        self.reject(dict(self.spend, end='2026-01-01'), 'service period')
        self.reject(dict(self.spend, recorded='2999-07-01T00:00:00Z'), 'future')
        self.reject(dict(self.spend, **{PRIVATE: PRIVATE}), 'unsupported')

    def test_row_numbers_follow_source_order(self):
        row = self.spend['rows'][2]
        original = row.copy()
        for changes, expected in (
            ({PRIVATE: PRIVATE}, 'unsupported'),
            ({'amount': PRIVATE}, 'decimal string'),
            ({'id': self.spend['rows'][1]['id']}, 'duplicate'),
            ({'eligible': -1}, 'whole'),
            ({'protected': 200_000}, 'requests'),
            ({'actor': 'person@'+PRIVATE}, 'alias'),
            ({'start': '2025-05-01'}, 'service period'),
        ):
            self.spend['rows'][2] = dict(original, **changes)
            self.reject(self.scenario, 'Row 3.*'+expected)

    def test_invalid_scenario_and_excess_precision(self):
        self.reject(dict(self.scenario, budget=PRIVATE), 'budget')
        self.reject(dict(self.scenario, terms={PRIVATE: {}}), 'contract')
        self.spend['rows'][0]['amount'] = '1.0000001'
        self.reject(self.scenario, 'precision')

    def test_active_source_survives_rejection_and_corrected_retry(self):
        data = json.dumps(self.spend)
        key = self.files.preflight(data)['upload']
        self.files.used(key, 'overview')
        self.reject({PRIVATE: PRIVATE}, 'spend-1')
        preview = self.files.preflight(data)
        self.assertEqual(self.files.read(key), data.encode())
        self.assertEqual(preview['amount'], 7940000000)
        self.assertNotIn('svc-inbox', json.dumps(preview))
        self.assertEqual(preview['eligible'], 0)
        self.assertTrue(preview['stale'])
        self.assertIsNone(preview['budget'])

    def test_unrecognized_exceptions_do_not_escape(self):
        with patch('opportunities.service.snapshot', side_effect=ValueError('Row 4: '+PRIVATE)):
            self.reject(self.scenario, 'format')

    def test_absent_and_zero_remain_distinct(self):
        del self.spend['statement']
        preview = self.files.preflight(json.dumps(dict(self.scenario, budget=0)))
        self.assertEqual(preview['budget'], 0)
        self.assertIsNone(preview['totals']['statement_delta'])
