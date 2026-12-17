"""Check the portfolio against known settlements and a separate row-wise oracle."""
from fractions import Fraction
import copy
from itertools import product
from math import comb
import random
import unittest

from opportunities.fixtures import demo
from opportunities.service import book
from opportunities.portfolio import solve


def settings(**edits):
    return dict(dict(budget=7_300_000_000, reserve=0, ceiling=None, exclude=[]), **edits)


def actions(plan):
    return {p['id']: p['action'] for p in plan['items']}


class Harbor(unittest.TestCase):
    def setUp(self):
        self.view = book(demo(), '2025-07-01')

    def test_minimal_is_not_the_largest_per_row(self):
        result = solve(self.view, settings())
        self.assertEqual((result['combinations'], result['feasible'], result['fits']), (16, 16, 5))
        self.assertEqual(result['required'], 640_000_000)
        self.assertEqual(result['bestSlowHeadroom'], -54_280_000)
        self.assertEqual(result['status'], 'fit')
        p = result['plans']['fewest']
        self.assertEqual(actions(p), {'triage':'route', 'extract':'clean'})
        self.assertEqual((p['net'],p['fee'],p['bill']), (652_000_000,120_000_000,7_288_000_000))
        self.assertEqual((p['routed'],p['skipped'],p['fallbacks'],p['protected']), (8000,1500,400,3000))
        self.assertEqual((p['headroom'],p['breakpoint']), (12_000_000,12_000_001))
        self.assertEqual((p['worstScenario'], p['worstHeadroom']), ('Slower adoption', -181_000_000))
        self.assertEqual(p['stress'], {'Slower adoption':459_000_000, 'Two extra days':600_400_000,
                                       'More fallbacks':556_000_000, 'Double setup':532_000_000})
        self.assertEqual(result['plans']['alternative']['headroom'], 97_000_000)
        step = result['plans']['step']
        self.assertEqual(actions(step), {'triage':'route','extract':'clean','digest':'clean'})
        self.assertEqual((step['fee'],step['net'],step['bill'],step['headroom']),
                         (140_000_000,776_000_000,7_164_000_000,136_000_000))
        self.assertEqual((step['routed'],step['skipped'],step['fallbacks'],step['protected']),
                         (8000,2700,400,3000))
        self.assertEqual(step['worstHeadroom'], -93_000_000)
        self.assertEqual(step, solve(self.view, settings(ceiling=140_000_000))['plans']['largest'])
        for key in ['largest','downside']:
            a = result['plans'][key]
            self.assertEqual(actions(a), {'triage':'route','digest':'clean','extract':'both'})
            self.assertEqual((a['bill'],a['net'],a['fee']), (7_079_000_000,861_000_000,240_000_000))
            self.assertEqual(a['worstHeadroom'], -54_280_000)

    def test_best_slower_adoption_can_be_outside_displayed_winners(self):
        data = demo()
        data['terms']['extract']['cleanFee'] = 109_000_000
        view = book(data, '2025-07-01')
        result = solve(view, settings(budget=view['amount']-300_000_000))
        # Route extraction without duplicate removal. Add triage and digest.
        self.assertEqual(result['bestSlowHeadroom'], 66_440_000+344_000_000+88_000_000-300_000_000)
        for plan in result['plans'].values():
            if plan:
                self.assertLess(plan['stress']['Slower adoption']-300_000_000,
                                result['bestSlowHeadroom'])

    def test_boundaries(self):
        tight = solve(self.view, settings(ceiling=119_000_000))
        self.assertEqual((tight['status'],tight['fits']), ('infeasible',0))
        self.assertEqual(tight['plans']['fewest']['headroom'], -148_000_000)
        blocked = solve(self.view, settings(exclude=['extract']))
        self.assertEqual(blocked['plans']['largest']['headroom'], -24_000_000)
        exact = solve(self.view, settings(reserve=12_000_000))
        self.assertEqual(exact['plans']['fewest']['headroom'], 0)
        above = solve(self.view, settings(reserve=12_000_001))
        self.assertEqual(above['plans']['fewest']['net'], 737_000_000)
        self.assertEqual(solve(self.view, settings(reserve=8_000_000_000))['status'], 'infeasible')
        for k in ('fewest', 'downside'):
            self.assertEqual(solve(self.view, settings(budget=self.view['amount']))['plans'][k]['items'], [])

    def test_no_step_without_a_fit_or_distinct_improvement(self):
        for cap in (119_000_000, 120_000_000, 140_000_000):
            plans = solve(self.view, settings(ceiling=cap))['plans']
            self.assertIsNone(plans['step'])
        # Changing more workflows can save more and cost less to set up.
        plans = solve(self.view, settings(reserve=12_000_001))['plans']
        self.assertEqual((plans['fewest']['net'],plans['fewest']['fee']), (737_000_000,220_000_000))
        self.assertEqual((plans['step']['net'],plans['step']['fee']), (776_000_000,140_000_000))

    def test_ineligible_is_not_infeasible(self):
        for edit in ({'currency':'GBP'}, {'statement':'0'}, {'statement':None}):
            data = demo()
            data['evidence'].update(edit)
            result = solve(book(data,'2025-07-01'),settings())
            self.assertEqual(result['status'],'unsupported')
            self.assertIsNone(result['bestSlowHeadroom'])
            self.assertFalse(any(result['plans'].values()))
        excluded = solve(self.view, settings(exclude=['triage','digest','extract']))
        self.assertEqual(excluded['status'], 'infeasible')
        self.assertEqual(excluded['plans']['largest']['bill'], self.view['amount'])

    def test_constraints_are_not_trusted(self):
        for opts in [settings(extra=True),settings(budget=True),settings(ceiling=0.1),
                     settings(reserve=-1),settings(budget=2**53),{},settings(exclude='triage'),
                     settings(exclude=[{}]),settings(exclude=['stale']),settings(exclude=['digest']*2)]:
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                solve(self.view, opts)

    def test_reordering_does_not_mutate_or_change_selection(self):
        original = copy.deepcopy(self.view)
        out = solve(self.view, settings())
        self.assertEqual(original, self.view)
        original['rows'].reverse()
        self.assertEqual(out, solve(original,settings()))

def contracts(prices, fees=None):
    # Entirely independent metered accounts with identical work and varying prices.
    d = demo()
    rows, terms = [], {}
    template = d['terms']['triage']
    for i,factor in enumerate(prices):
        key = f'r{i:03}'
        rows.append(dict(d['evidence']['rows'][0], id=key, account=key, amount=str(1200*factor)))
        terms[key] = dict(template, price=10_000*factor)
        if fees is not None:
            terms[key]['routeFee'] = fees[i]*10**6
    d['evidence'].update(rows=rows, statement=str(1200*sum(prices)))
    d['terms'] = terms
    return book(d,'2025-07-01')


class Scale(unittest.TestCase):
    def test_streaming_group_after_a_single_independent_change(self):
        data = demo()
        triage, extract = data['evidence']['rows'][:2]
        copies = [dict(extract,id=f'e{i:02}',account=f'a{i:02}') for i in range(30)]
        data['evidence'].update(rows=[triage]+copies, statement=str(1200+30*720))
        data['terms'] = {'triage':data['terms']['triage'],
                         **{r['id']:data['terms']['extract'] for r in copies}}
        view = book(data,'2025-07-01')
        result = solve(view,settings(budget=view['amount']-6_200_000_000))
        self.assertEqual(result['states'], 2*comb(33,3))
        self.assertEqual(result['feasible'], str(2*4**30))
        self.assertEqual(result['plans']['fewest']['net'], 6_202_000_000)
        step = result['plans']['step']
        # Route triage. Remove duplicates on all 30 records. Switching models
        # too adds $85 after $100 setup per record until the target is beaten.
        self.assertEqual(step['fee'], (100+30*20+11*100)*10**6)
        self.assertEqual(step['net'], (492+30*160+11*85)*10**6)
        self.assertEqual(actions(step)['triage'], 'route')
        self.assertEqual(list(actions(step).values()).count('both'), 11)

    def test_equal_fees_prefer_benefit_then_fewer_changes_then_stable_ids(self):
        view = contracts([3,4,2,2,3,4], [300,400,200,200,400,400])
        c = settings(budget=view['amount']-1_400_000_000)
        # A pair and two single changes yield the same $1,968 at $400.
        step = solve(view,c)['plans']['step']
        self.assertEqual(actions(step), {'r001':'route'})
        self.assertEqual((step['net'],step['fee']), (1_968_000_000,400_000_000))
        view['rows'].reverse()
        self.assertEqual(step, solve(view,c)['plans']['step'])

    def test_same_net_as_largest_can_require_less_setup_but_more_work(self):
        view = contracts([11,15,7,7], [1900,2500,954,954])
        c = settings(budget=view['amount']-4_200_000_000, ceiling=2_500_000_000)
        plans = solve(view,c)['plans']
        self.assertEqual(list(actions(plans['largest'])), ['r001'])
        self.assertEqual(list(actions(plans['step'])), ['r002','r003'])
        self.assertEqual(plans['step']['net'], plans['largest']['net'])
        self.assertLess(plans['step']['fee'], plans['largest']['fee'])

    def test_count_equivalent_contracts_without_losing_distinct_ids(self):
        v = contracts([1]*60)
        c = settings(budget=v['amount']-3*492_000_000,ceiling=400_000_000)
        result = solve(v,c)
        self.assertTrue(result['complete'])
        self.assertEqual(result['combinations'],str(2**60))
        self.assertEqual(result['fits'],comb(60,3)+comb(60,4))
        fewest = result['plans']['fewest']
        self.assertEqual(list(actions(fewest)), ['r000','r001','r002'])
        self.assertEqual(result['plans']['alternative']['net'],4*492_000_000)
        self.assertEqual(result['plans']['downside']['worstHeadroom'],-100_000_000)
        v['rows'].reverse()
        self.assertEqual(solve(v,c), result)

    def test_limit_is_not_a_proof_of_infeasibility(self):
        v = contracts(range(1,30))
        result = solve(v,settings())
        self.assertEqual(result['status'],'limited')
        self.assertFalse(result['complete'])
        self.assertIsNone(result['fits'])
        self.assertIsNone(result['bestSlowHeadroom'])
        self.assertFalse(any(result['plans'].values()))


class GeneratedOracle(unittest.TestCase):
    def test_random_baskets_and_shocks_with_independent_flat_rate_settlement(self):
        # New accounts derived from a different call mix. Fees, rate, adoption and
        # fallback count are re-evaluated here, without the production price function.
        rng = random.Random(71628)
        for case in range(36):
            d = demo()
            source = d['evidence']['rows'][1]
            t = d['terms']['extract']
            rows, terms, choices = [], {}, []
            excluded = []
            for i in range(rng.randint(2,5)):
                key = f'unit-{i}'
                rate = rng.choice((1,2,3))
                rows.append(dict(source, id=key, account=key, amount=str(720*rate)))
                clean_fee, route_fee = rng.randrange(180), rng.randrange(180)
                terms[key] = dict(t, price=10000*rate, cleanFee=clean_fee*10**6,
                                  routeFee=route_fee*10**6)
                if rng.random() < 0.15:
                    excluded.append(key)
                    continue

                options = []
                for clean, route in product((0,1),repeat=2):
                    fee = clean_fee*clean + route_fee*route
                    def improvement(percent=100, fallback=5, multiplier=1):
                        removed = 1500*clean*percent//100
                        moved = (3000-500*clean)*route*percent//100
                        retry = (moved*fallback + 99)//100
                        return ((12*removed+8*moved-12*retry)*rate - 100*multiplier*fee)*10000
                    if not (clean or route) or improvement()>0:
                        options.append((int(bool(clean or route)), fee*10**6, improvement(),
                                        improvement(75), improvement(Fraction(280,3)), improvement(fallback=15),
                                        improvement(multiplier=2)))
                choices.append(options)
            d['evidence'].update(rows=rows,statement=str(sum(int(r['amount']) for r in rows)))
            d['terms']=terms
            view=book(d,'2025-07-01')
            gap=rng.randrange(-100,900)*10**6
            cap=rng.randrange(0,450)*10**6
            c=settings(budget=view['amount']-gap,ceiling=cap,exclude=excluded)
            all_plans=[tuple(map(sum,zip(*b))) if b else (0,)*7 for b in product(*choices)]
            allowed=[p for p in all_plans if p[1]<=cap]
            fits=[p for p in allowed if p[2]>=gap]
            def more(p):
                return -p[2],p[0],p[1]
            def less(p):
                return p[0],p[1],-p[2]
            def risk(p):
                return (max(0,gap-min(p[2:])),*less(p))
            result=solve(view,c)
            with self.subTest(case=case):
                self.assertEqual(result['combinations'],len(all_plans))
                self.assertEqual(result['feasible'],len(allowed))
                self.assertEqual(result['fits'],len(fits))
                self.assertEqual(result['bestSlowHeadroom'],max(p[3] for p in allowed)-gap)
                for key,rank,group in [('fewest',less if fits else more,fits or allowed),
                                       ('largest',more,allowed),('downside',risk,allowed)]:
                    p=result['plans'][key]
                    vector=(len(p['items']),p['fee'],p['net'],*p['stress'].values())
                    self.assertIn(vector,allowed)
                    self.assertEqual(rank(vector),min(map(rank,group)))

                # Select directly from all row combinations without pruning.
                baseline = min(fits,key=less,default=None)
                better = [p for p in fits if p[2] > baseline[2]]
                step = result['plans']['step']
                winner = min(better, key=lambda p:(p[1],-p[2],p[0]), default=None)
                if winner is None or winner[:3] == min(allowed,key=more)[:3]:
                    self.assertIsNone(step)
                else:
                    vector = (len(step['items']),step['fee'],step['net'],*step['stress'].values())
                    self.assertIn(vector,better)
                    self.assertEqual(vector[:3],winner[:3])
