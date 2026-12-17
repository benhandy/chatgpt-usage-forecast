"""Fictional operator templates. Workflow totals represent one isolated service."""
from .ingest import outcomes


def template(kind):
    meta = dict(schema='spend-1', workspace='demo', source=kind, revision=1, currency='USD',
                start='2024-11-01', end='2024-11-02', recorded='2024-11-03T00:00:00Z')
    if kind == 'workflow':
        # Keep business IDs at the producer. One logical job can have many attempts.
        jobs = [('job-1', False), ('job-1', True), ('job-2', True), ('job-3', True)]
        return dict(meta, statement='0.48', rows=[
            dict(id='triage-01', account='org-01', project='proj-1', provider='OpenAI',
                 product='API', actor_type='service', actor='svc-support', owner='ops',
                 team='Support', workflow='Ticket triage', model='Base-1', amount='0.48',
                 unit='tokens', units=4000, cached=60, uncached=3540, requests=len(jobs),
                 outcomes=outcomes(jobs), retries=1, failures=1, latency_ms=260,
                 protected=2, eligible=2, duplicates=0, overlap=0)])
    if kind == 'openai':
        def bucket(**fields):
            return dict(object='page', has_more=False, next_page=None, data=[
                dict(object='bucket', start_time=1730419200, end_time=1730505600,
                     results=[dict(project_id='proj-1', **fields)])])
        return dict(meta, account='org-01', product='API', statement='1.20',
                    usage=bucket(input_tokens=5000, input_cached_tokens=900,
                                 input_uncached_tokens=4100, output_tokens=2820, num_model_requests=12),
                    cost=bucket(amount=dict(currency='usd', value='1.20')),
                    mappings=[dict(provider='OpenAI', product='API', account='org-01',
                                   project='proj-1', start='2024-11-01', end='2024-12-01',
                                   basis_points={'Finance': 2000, 'Support': 7500})])

    def page(**fields):
        return dict(has_more=False, next_page=None, data=[
            dict(starting_at='2024-11-01T00:00:00Z', ending_at='2024-11-02T00:00:00Z',
                 group=dict(claude_project_id='proj-1', model='demo-model'), **fields)])
    return dict(meta, account='org-02', product='Claude Enterprise',
                usage=page(usage=dict(requests=42, total_tokens=40823,
                                      uncached_input_tokens=30823, cache_read_input_tokens=2000,
                                      output_tokens=8000)),
                cost=page(cost=dict(requests=42, currency='USD', amount='183.10', list_amount='200')),
                statement='1.831')
