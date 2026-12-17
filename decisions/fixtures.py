"""Fictional Northstar service records. All rates are integer US cents per call."""
from datetime import date

STAGES = (20, 27, 30, 30)
CASES = ('June', 'Healthy', 'Incomplete', 'Corrected', 'Tight budget', 'Quality failure', 'Stale')
# Cohorts are mutually exclusive. Eligibility is independently attested per cohort.
COHORTS = (
    # id, provider, model, project, department, owner, masked key, workload, evidence
    ('batch', 'OpenAI API', 'Atlas', 'Inbox', 'Product', 'Alex Kim', '••18', 'Triage', 'Evaluated'),
    ('repeat', 'OpenAI API', 'Atlas', 'Inbox', 'Product', 'Alex Kim', '••18', 'Triage', 'Duplicate + evaluated'),
    ('echo', 'OpenAI API', 'Atlas', 'Inbox', 'Product', 'Alex Kim', '••18', 'Indexing', 'Duplicate'),
    ('answer', 'Gemini', 'Beacon', 'Support', 'Service', 'Sam Ellis', '••51', 'Customer replies', 'Protected'),
    ('retry', 'Gemini', 'Beacon', 'Support', 'Service', 'Sam Ellis', '••51', 'Customer replies', 'Required retry'),
    ('shared', 'Gemini', 'Scout', 'Platform', 'Shared', 'Service key', '••72', 'Retrieval', 'Shared'),
    ('unknown', 'OpenAI API', 'Atlas', 'Unknown', 'Unassigned', 'Unassigned', '••90', 'Unknown', 'Unclassified'),
)
COLUMNS = ('id', 'provider', 'model', 'project', 'department', 'owner', 'key', 'workload', 'evidence')
# One distinct outcome count per UTC day, never repeated in the cost table.
MAY = (1200, 300, 450, 1500, 100, 900, 100)
JUNE = (2400, 600, 900, 2000, 200, 1050, 200)
REVIEW = (2400, 0, 0, 2300, 200, 1050, 200)
RATES = (8, 8, 8, 5, 5, 4, 8)


def fixture(case='June', stage=0):
    through = STAGES[stage]
    days = []
    for month in (5, 6):
        for d in range(1, through + 1):
            later = month == 6 and d > 20
            calls = list(MAY if month == 5 else REVIEW if later else JUNE)
            rates = list(RATES)
            # Two offsetting changes keep daily spend and the seven-day basket constant.
            if month == 6 and d in (19, 20):
                sign = 1 if d == 20 else -1
                calls[5] += sign * 750
                calls[3] -= sign * 600
            if later:
                rates[0] = 3
            if case == 'Corrected' and (month, d) == (6, 18):
                calls[6] += 100
            if case == 'Incomplete' and (month, d) == (6, 20):
                calls[3:6] = [None] * 3
            days.append(dict(date=date(2025, month, d).isoformat(), calls=calls,
                             rates=rates, successes=2000 if month == 5 else 4000))
    budget = {'Healthy': 1600000, 'Tight budget': 1100000}.get(case, 1200000)
    return dict(schema='northstar-1', currency='USD', budget=budget, days=days)


def records(source):
    for day in source['days']:
        for meta, n, rate in zip(COHORTS, day['calls'], day['rates']):
            if n is not None:
                row = dict(zip(COLUMNS, meta))
                if day['date'] > '2025-06-20' and row['id'] == 'batch':
                    row.update(model='Swift', evidence='Observed route')
                rate_id = f"{row['model']}-{rate}c"
                yield dict(row, date=day['date'], calls=n, rate=rate, rateId=rate_id,
                           amount=n * rate, ref=day['date'] + '/' + meta[0])
