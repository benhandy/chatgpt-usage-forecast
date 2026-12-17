"""Fictional operator attestations. No private traffic or provider rate assumptions."""
from decimal import Decimal


def evaluation(workflow, model, critical=False):
    return dict(workflow=workflow, baseline=model, candidate='Swift v2', region='US',
                tested='2025-06-28', dataset='paired-12', rubric='review-3',
                pairs=[dict(id=f'C{i}', base=True, candidate=i != 1,
                            baseMs=330+i, candidateMs=250+i if i else 440,
                            fallbackMs=130 if 1<=i<=5 else 0, critical=i == 1 and critical) for i in range(100)])


def demo():
    rows, terms = [], {}

    def add(key, name, team, model, calls, amount, *, provider='OpenAI', product='API',
            actor=None, eligible=0, protected=0, duplicates=0, overlap=0, retries=0,
            pool=0, fixed=0, route_fee=100, critical=False, prior=0, seat=False):
        rows.append(dict(id=key, provider=provider, product=product, account='acct-'+key,
                         project='project-'+key, workflow=name, team=team, model=model,
                         actor=actor, actor_type='person' if actor and actor.startswith('p-') else
                         'service' if actor else 'unknown', owner='ops-'+team.lower(),
                         unit='credits' if seat else 'tokens', units=calls*200, cached=calls*20,
                         uncached=calls*180, amount=str(amount), requests=calls, outcomes=calls-duplicates-retries,
                         eligible=eligible, protected=protected, overlap=overlap, duplicates=duplicates,
                         retries=retries, failures=retries, latency_ms=380))
        if not seat:
            terms[key] = dict(region='US', evaluation=evaluation(name, model, critical),
                              price=10000, fixed=fixed*1000000, pool=pool, minimum=0, tier=0, tail=0,
                              baseUnits=12, candidateUnits=4, fallbackBps=500, rollout=100,
                              activationDays=0, routeFee=route_fee*1000000, cleanFee=20000000,
                              attested=True, independent=True, priorCalls=prior or calls,
                              priorBaseUnits=12, priorPrice=10000)

    add('triage','Support triage','Support','Atlas v4',10000,1200,
        actor='svc-inbox', eligible=8000, protected=2000, prior=7500)
    add('extract','Invoice extraction','Finance','Atlas v4',6000,720,actor='svc-books',
        provider='Anthropic', product='Claude Console', eligible=3000, protected=1000,
        duplicates=1500, overlap=500, retries=300, prior=5000)
    add('digest','Daily digest','Growth','Atlas v3',5000,600,duplicates=1200,
        actor='svc-digest', retries=500, prior=3200)
    add('research','Research synthesis','Research','Atlas v4',65000,3200,
        actor='p-72', eligible=55000, protected=10000, fixed=3200, pool=900000, route_fee=140)
    add('contract','Contract review','Legal','Atlas v4',12000,1440,
        actor='p-81', eligible=6000, protected=6000, critical=True)
    add('workspace','Workspace seats','Design','Managed',3000,470,
        product='ChatGPT Enterprise',seat=True,actor='p-17')
    rows.append(dict(id='shared',provider='Anthropic',product='Claude Enterprise',
                     account='shared-group',amount='310',unit='credits',units=5600))
    statement = str(sum(Decimal(r['amount']) for r in rows))
    return dict(evidence=dict(schema='spend-1', workspace='Harbor', source='gateway-1',
                start='2025-06-01', end='2025-07-01', recorded='2025-07-01T00:00:00Z',
                revision=1,currency='USD',rows=rows,statement=statement),
                terms=terms,budget=7300000000)
