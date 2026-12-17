import json
import unittest
from evidence.ingest import loads, normalize
from evidence.providers import convert


def event(project='proj-x', amount='0.004'):
    def page(kind):
        result = dict(project_id=project)
        if kind == 'cost':
            result['amount'] = dict(currency='usd', value=amount)
        else:
            result.update(input_tokens=1100, input_cached_tokens=100,
                          input_uncached_tokens=1000, output_tokens=507, num_model_requests=4)
        return dict(has_more=False, next_page=None,
                    data=[dict(start_time=1730419200, end_time=1730505600, results=[result])])
    return dict(schema='spend-1', workspace='w1', source='provider', revision=1,
                start='2024-11-01', end='2024-11-02', recorded='2024-11-03T00:00:00Z',
                currency='USD', account='org-x', product='API', usage=page('usage'), cost=page('cost'))


def claude():
    data = event()
    data['product'] = 'Claude Enterprise'
    for key in ('usage', 'cost'):
        item = dict(starting_at='2024-11-01T00:00:00Z', ending_at='2024-11-02T00:00:00Z',
                    group=dict(claude_project_id='proj-1', model='triage-1'))
        if key == 'cost':
            item['cost'] = dict(currency='USD', amount='0.004', requests=2, list_amount='1.2')
        else:
            item['usage'] = dict(total_tokens=900, requests=2, cache_read_input_tokens=203,
                                 uncached_input_tokens=111, output_tokens=586)
        data[key]['data'] = [item]
    return data


class Providers(unittest.TestCase):
    def test_project_only(self):
        raw = event()
        raw['cost']['data'][0]['results'][0]['amount']['value'] = .0000003
        result = normalize(convert(loads(json.dumps(raw))))
        self.assertEqual(result['totals']['amount'], '0.0000003')
        self.assertEqual(result['totals']['unallocated'], '0.0000003')
        row = result['rows'][0]
        self.assertEqual(row['project'], 'proj-x')
        self.assertEqual(row['units'], 1607)
        self.assertEqual(row['uncached'], 1000)
        self.assertIsNone(row['actor'])
        self.assertIsNone(row['workflow'])

    def test_analytics_current(self):
        raw = claude()
        result = normalize(convert(raw))
        self.assertEqual(result['totals']['amount'], '0.00004')
        self.assertEqual(result['rows'][0]['model'], 'triage-1')
        self.assertEqual(result['rows'][0]['cached'], 203)
        with self.assertRaises(ValueError):
            convert(dict(raw, product='Claude Console'))

    def test_empty_outside_bucket_and_unmatched_cost(self):
        raw = event()
        raw['cost']['data'][0]['results'].append(dict(project_id='unowned',
            amount=dict(currency='usd', value='0.42')))
        result = normalize(convert(raw))
        self.assertIsNone(result['rows'][1]['units'])
        self.assertEqual(result['totals']['unallocated'], '0.424')
        raw['usage']['data'].append(dict(start_time=0, end_time=86400, results=[]))
        with self.assertRaises(ValueError):
            convert(raw)

    def test_duplicate_pages_scope_and_privacy(self):
        for make in (event, claude):
            for key in ('cost', 'usage'):
                raw = make()
                page = raw[key]
                page['data'] *= 2
                with self.assertRaises(ValueError):
                    convert(raw)
                for change in (dict(has_more=True), dict(next_page='still-more'), dict(data=[])):
                    raw = make()
                    raw[key].update(change)
                    with self.assertRaises(ValueError):
                        convert(raw)
        for change in (dict(project_id='other'), dict(project_id=['bad']),
                       dict(user_id='person'), dict(model='model'), dict(prompt='private')):
            raw = event()
            raw['usage']['data'][0]['results'][0].update(change)
            with self.assertRaises(ValueError):
                convert(raw)
        raw = claude()
        raw['cost']['data'][0]['group'].update(actor=dict(name='private'))
        with self.assertRaises(ValueError):
            convert(raw)

    def test_claude_total_includes_output(self):
        data = claude()
        data['usage']['data'][0]['usage']['output_tokens'] = 9000
        with self.assertRaises(ValueError):
            convert(data)
