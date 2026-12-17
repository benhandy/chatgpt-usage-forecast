import unittest
from decisions.optimizer import calendar_cost, rank


class Parity(unittest.TestCase):
    def test_delay_expiry_and_harm(self):
        self.assertEqual([1000-calendar_cost(1000, 40, 50, d, 29)
                          for d in (25, 28, 30)], [150, 30, 0])
        self.assertEqual(calendar_cost(1000, 20, 50, 28, 28), 1030)

    def test_fewer_actions_win_on_equal_exposure(self):
        self.assertLess(rank(dict(gap=0, actions=[], burden=0, cost=200)),
                        rank(dict(gap=0, actions=['skip'], burden=1, cost=100)))

from lab.contracts import Terms, terms


class Contracts(unittest.TestCase):
    def test_minimum_and_tiers(self):
        t = Terms('a', 'fixed', 0, minimum=100000)
        self.assertEqual(t.bill(95000), t.bill(80000))
        self.assertEqual(t.bill(120000)-t.bill(90000), 20000)
        t = Terms('a', 'tier', 0, rate=10, tier=1000, tail=6)
        self.assertEqual([t.bill(q) for q in (900, 1000, 1001, 1500)], [9000,10000,10006,13000])

    def test_credit_contract(self):
        t = Terms('a', 'credit', 0, rate=6, pool=1000)
        self.assertEqual([t.bill(q) for q in (950, 1000, 1100)], [0,0,600])
        self.assertEqual(terms(5, 4).seats, 45)
        self.assertEqual(terms(3, 6).bill(0), 402500)

    def test_quarterly_expiry(self):
        t = Terms('a', 'Quarterly pool', 0, rate=5, pool=3000)
        def total(seq):
            paid = carry = 0
            for i,q in enumerate(seq, 1):
                paid += t.bill(q, carry)
                carry = t.advance(carry, q, i)
            self.assertEqual(carry, 0)
            return paid
        self.assertEqual(total([1200,1000,1100])-total([1000,1000,1100]), 1000)
        self.assertEqual(total([900]*3), total([800]*3))
        self.assertEqual(total([3500,100,100]), 3500)

from lab.world import generate, EVENTS, DEFAULT


class World(unittest.TestCase):
    def test_calendar_and_seeds(self):
        a = generate(1, 0, 2, [], 2024)
        self.assertEqual(len(a['truth']), 29)
        self.assertEqual(len(a['stream']), 85)
        generate(1, 3, 3)
        self.assertEqual(a, generate(1, 0, 2, [], 2024))
        self.assertNotEqual(a, generate(2, 0, 2, [], 2024))

    def test_all_incidents(self):
        for kind in EVENTS:
            w = generate(2, 0, 4, [dict(kind=kind, start=10, days=2, strength=200)])
            self.assertEqual(len(w['truth']), 30)
            if kind == 'Missing feed':
                self.assertEqual(len(w['stream']),84)
            if kind == 'Correction':
                self.assertEqual(len(w['stream']),88)

    def test_holiday_volume(self):
        def total(month):
            return sum(r['outcomes'] for r in generate(5,2,month,[])['truth'])
        self.assertGreater(total(11), total(9))

from lab.evidence import snapshot, rate_at


class Cutoff(unittest.TestCase):
    def test_revision(self):
        world = generate(1,0,1,[dict(kind='Correction', start=9, days=1, strength=200)])
        old = snapshot(world,10)
        self.assertEqual(snapshot(world,12)['days'][8]['revision'],2)
        self.assertEqual(old['days'][8]['revision'],1)

    def test_no_lookahead(self):
        a = generate(1,0,1,[])
        b = generate(1,0,1,[dict(kind=k,start=15,days=3,strength=210)
                            for k in EVENTS if k!='Discount ends'])
        self.assertEqual(snapshot(a,14),snapshot(b,14))
        self.assertTrue(snapshot(b,16)['missing'])
        self.assertNotIn('adoption',snapshot(a,14)['days'][-1])

    def test_announced_change(self):
        w=generate(3,0,4,[dict(kind='Discount ends',start=20,days=6,strength=200)])
        self.assertEqual(rate_at(snapshot(w,13),20),100)
        self.assertEqual(rate_at(snapshot(w,14),20),125)

from lab.forecasting import forecasts, METHODS


class Forecasts(unittest.TestCase):
    def test_flat_history(self):
        w = generate(4,0,2,[])
        for r in w['stream']:
            r.update(batch=100, batchRate=8, overlap=0, duplicate=0, protected=0, retries=0)
        self.assertEqual(forecasts(snapshot(w,7)), {k:22400 for k in METHODS})
        self.assertEqual(forecasts(snapshot(w,6)), {})
        self.assertFalse(forecasts(snapshot(w,15,controls={'lag':1})))

    def test_surprise(self):
        a = generate(2,3,7,[])
        b = generate(2,3,7,[dict(kind='Rate hike',start=18,days=8,strength=250)])
        self.assertEqual(forecasts(snapshot(a,17)),forecasts(snapshot(b,17)))

from lab.policy import recommend


class Options(unittest.TestCase):
    def test_budget_and_guards(self):
        w = generate(3,0,2,[])
        self.assertEqual(recommend(snapshot(w,10,controls={'budget':200}))['pick'],'hold')
        result = recommend(snapshot(w,10,controls={'floor':100}))
        self.assertNotIn('route', [x['key'] for x in result['choices']])
        self.assertEqual(recommend(snapshot(w,27))['pick'],'hold')
        self.assertIsNone(recommend(snapshot(w,5))['pick'])

    def test_same_baseline(self):
        for company in range(6):
            v=snapshot(generate(9,company,5,[]),11)
            self.assertEqual(recommend(v)['forecast'],forecasts(v)['Recent'])

from lab.settlement import execute, settle


class Actuals(unittest.TestCase):
    def test_independent_tally(self):
        row = dict(batch=2400,batchRate=8,overlap=600,duplicate=900,protected=1000,retries=10,
                   quality=99,latency=350,rate=100,adoption=100)
        units, skipped, moved, pause = execute(row, ['skip','Swift'], dict(DEFAULT,rollout=100))
        self.assertEqual((skipped,moved,pause),(550,1400,False))
        self.assertEqual(units, (3900-550-1400)*8+1400*3+5050)
        row['quality']=80
        self.assertEqual(execute(row,['Swift'],DEFAULT)[2:],(0,True))

    def test_fees_and_failures(self):
        w = generate(7,0,1,[dict(kind='Failed rollout',start=1,days=31,strength=100)])
        a = settle(w,0,DEFAULT)
        b = settle(w,0,DEFAULT,'both',10,detail=True)
        self.assertEqual(b['cost']-a['cost'],20000)
        self.assertEqual(b['path'][-1],b['cost'])
        self.assertEqual(a['outcomes'],b['outcomes'])
        self.assertEqual(settle(w,0,DEFAULT,'both',29,7)['fee'],0)

from lab.scoring import score, confusion, errors


class Scores(unittest.TestCase):
    def test_known_scores(self):
        r=errors([(110,100),(80,100),(10,0)])
        self.assertEqual((r['bias'],r['mae'],r['wape']),(0,40/3,0.2))
        q=confusion(3,1,4,2)
        self.assertEqual((q['precision'],q['recall'],q['fpr']),(0.75,0.6,0.2))
        self.assertIsNone(confusion(0,0,0,0)['precision'])
        self.assertIsNone(errors([(1,0)])['wape'])

    def test_uncovered_and_prebreach(self):
        w=generate(9,0,5,[])
        actual,stats,_=score(w,0,DEFAULT)
        m=stats['Recent']
        self.assertEqual(sum(m[k] for k in ('tp','fp','tn','fn')), (actual['crossing'] or 31)-7)
        _,stats,_=score(w,0,dict(DEFAULT,lag=1))
        self.assertEqual(stats['Recent']['episode'],'uncovered')

from lab.policy import decide


class Challenger(unittest.TestCase):
    def test_confirmation_and_deadline(self):
        result=dict(pick='clean',forecast=106,choices=[dict(key='clean',gap=0,tomorrow=100)])
        self.assertEqual(decide('Threshold',result,100),'clean')
        self.assertEqual(decide('Confirmation',result,100),'hold')
        self.assertEqual(decide('Confirmation',result,100,True),'clean')
        result['choices'][0]['tomorrow']=101
        self.assertEqual(decide('Confirmation',result,100),'clean')
        self.assertIsNone(decide('Threshold',dict(pick=None),100))

from lab.experiment import cycle, fork
from lab.policy import POLICIES


class Forks(unittest.TestCase):
    def test_order_and_conservation(self):
        w=generate(4,0,6)
        incoming=dict.fromkeys(('None',*POLICIES),0)
        r=cycle(w,incoming,DEFAULT)
        self.assertEqual(r,cycle(w,incoming,DEFAULT,strategies=POLICIES[::-1]))
        self.assertGreaterEqual(r['regret'],0)
        self.assertEqual(r['delay']['0'],0)
        for path in r['paths'].values():
            self.assertEqual(path['cost'],path['billed']+path['fee'])

    def test_quarter_fork(self):
        a,b,c=[generate(5,4,m,[]) for m in (1,2,3)]
        r=fork(a,0,DEFAULT,'hold',7,[b,c])
        qty=sum(settle(w,0,DEFAULT)['units'] for w in (a,b,c))
        self.assertEqual(r['horizon'],540000+5*max(0,qty-970000))

from lab.world import history


class SeasonalHistory(unittest.TestCase):
    def test_prior_month_matches(self):
        a = generate(3,0,1)
        b = history(3,0,2)
        self.assertEqual([r['batch'] for r in a['stream'] if r['day']>0],
                         [r['batch'] for r in b['stream'] if -31<r['day']<=0])

    def test_missing_weekday_is_unavailable(self):
        v=snapshot(generate(42,5,1,[]),7)
        v['history']=[r for r in v['history'] if r['day']!=-14]
        self.assertNotIn('Weekday',forecasts(v))

from lab.scoring import summary


class Reports(unittest.TestCase):
    def test_summary(self):
        w=generate(4,0,6,[])
        row=cycle(w,dict.fromkeys(('None',*POLICIES),0),DEFAULT)
        report=summary([dict(row,company=0,seed=5)])
        self.assertEqual(report['n'],1)
        self.assertEqual(report['policies']['None']['benefit'],0)
        self.assertEqual(report['forecasts']['Cycle']['horizons']['1']['n'],1)

    def test_no_valid_observations(self):
        self.assertFalse(summary([])['extremes'])
        self.assertIsNone(summary([])['p95'])

from lab.replay import evidence, prepare, reveal


class Reveal(unittest.TestCase):
    def test_redacted_prefix(self):
        a=generate(4,0,6,[])
        b=generate(4,0,6,[dict(kind='Failed rollout',start=15,days=11,strength=200)])
        x=evidence(snapshot(a,14),True)
        self.assertEqual(x,evidence(snapshot(b,14),True))
        for key in ('events','paths','pick','truth','seed','adoption'):
            self.assertNotIn(key,x)

    def test_hold_and_delay(self):
        r=reveal(2,0,2,12,0,choice='hold',delay=7)
        self.assertEqual(r['paths']['none'],r['paths']['mine'])
        self.assertEqual(r['timing'],[0]*8)
        self.assertEqual(len(r['paths']['mine']['path']),28)
        self.assertEqual(reveal(1,4,4,10,0)['horizon'],6)

    def test_unsupported_inputs(self):
        for invalid in ({'floor':89},{'demand':True},{'rate':-1}):
            with self.assertRaises(ValueError):
                prepare(1,0,2,invalid)
        with self.assertRaises(ValueError):
            prepare(1,0,2,{},[{}])

    def test_lag_sweep_restores_current_evidence(self):
        r = reveal(2,0,2,12,0,{'lag':1},[])
        self.assertIsNone(r['pick'])
        self.assertIsNotNone(r['switches']['lag'][0][1])
        self.assertIsNone(r['switches']['lag'][1][1])

from lab.protocol import HELD_OUT, DEVELOPMENT, DEMO, protocol, digest


class Protocol(unittest.TestCase):
    def test_registration(self):
        self.assertEqual(len(set(HELD_OUT)),20)
        self.assertFalse(set(HELD_OUT)&{DEMO,*DEVELOPMENT})
        self.assertEqual(digest(protocol()),digest(protocol()))

from lab.runner import save, read, annual
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


class Storage(unittest.TestCase):
    def test_integrity(self):
        with TemporaryDirectory() as folder:
            p=Path(folder)/'file'
            save(p,{'n':1})
            self.assertEqual(read(p),{'n':1})
            p.write_text('{}')
            with self.assertRaises(ValueError):
                read(p)

    def test_resume(self):
        with TemporaryDirectory() as folder, patch('lab.runner.year',return_value=[1]*72) as compute:
            annual(1,Path(folder))
            annual(1,Path(folder))
            self.assertEqual(compute.call_count,1)
            next(Path(folder).glob('*.json')).write_text('corrupt')
            annual(1,Path(folder))
            self.assertEqual(compute.call_count,2)

from lab.blind import begin, access


class Blind(unittest.TestCase):
    def test_freeze(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/'db'
            case=begin(path)
            self.assertFalse({'truth','pick','seed','engine','events'} & case.keys())
            read_req=dict(token=case['token'],op='reopen')
            with self.assertRaises(ValueError):
                access(path,read_req)
            choose=dict(read_req,op='commit',choice='hold',delay=3)
            shown=access(path,choose)
            self.assertEqual(shown,access(path,read_req))
            with self.assertRaises(ValueError):
                access(path,choose)
            self.assertNotEqual(case['token'],begin(path)['token'])

from lab.service import query


class Demo(unittest.TestCase):
    def test_bad_seed(self):
        with self.assertRaises(ValueError):
            query(Path('.'),dict(op='year',seed=999))

    def test_absent_study(self):
        with TemporaryDirectory() as tmp:
            self.assertTrue(query(Path(tmp),dict(op='study'))['missing'])

class EvidenceAudit(unittest.TestCase):
    def test_new_information_only_after_reveal(self):
        events=[dict(kind='Correction',start=8,days=1,strength=200),
                dict(kind='Reporting lag',start=11,days=1,strength=200)]
        w,cfg,_=prepare(2,0,2,events=events)
        self.assertNotIn('updates',evidence(snapshot(w,10),True))
        changes=reveal(2,0,2,10,0,events=events)['updates']
        self.assertIsNone(changes[0]['pick'])
        self.assertEqual(changes[0]['missing'],[11])
        self.assertEqual(changes[0]['published'][0]['revision'],2)
        self.assertEqual(changes[1]['day'],13)

    def test_poison_all_future_data(self):
        events=[dict(kind='Correction',start=9,days=8,strength=200),
                dict(kind='Rate hike',start=14,days=9,strength=300)]
        w,cfg,_=prepare(2,0,2,events=events)
        def frozen():
            view=snapshot(w,10)
            f=forecasts(view)
            return (view,evidence(view,True),recommend(view),f,
                    {k:v>view['contract'].budget for k,v in f.items() if v is not None})
        import copy
        expected=copy.deepcopy(frozen())
        for r in w['stream']:
            if r['recorded']>10 or r['day']>10:
                r.update(batch=999999,rate=876,quality=0,revision=999)
        w['truth'][10:]=[{} for row in w['truth'][10:]]
        w['events'].clear()
        w['schedule'][0]['rate']=999
        self.assertEqual(expected,frozen())

    def test_company_independence(self):
        from lab.experiment import year
        self.assertEqual(year(2,[0]),year(2,[3,0])[12:])

class Breakdowns(unittest.TestCase):
    def test_company_totals_and_direction(self):
        from lab.service import diagnostics
        from lab.experiment import year
        rows = year(13,[1,4])
        d = diagnostics(rows)
        self.assertEqual(sum(c['benefit'] for c in d['companies']),
                         summary(rows)['policies']['Incumbent']['benefit'])
        self.assertTrue(d['examples'])
        for e in d['examples']:
            self.assertEqual(e['ref'][1],1)
            p=rows[e['ref'][2]-1]['paths']
            self.assertEqual(e['difference'],p['Incumbent']['cost']-p['Confirmation']['cost'])
        self.assertIsNone(diagnostics([])['amounts']['harm'])

    def test_one_day_link_preserves_signed_delta(self):
        from lab.experiment import year
        from lab.service import diagnostics
        rows=year(3,[0])
        rows[4]['delay']['1']=-999999
        rows[4]['covered']=True
        d=diagnostics(rows)['companies'][0]
        self.assertEqual(d['wait'], [3,0,5])
        self.assertGreaterEqual(d['delayHelps'],1)

class BlindRace(unittest.TestCase):
    def test_exactly_one_commit_across_two_tabs(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'blind.db'
            case = begin(path)
            gate = Barrier(2)
            def attempt(delay):
                gate.wait(timeout=5)
                try:
                    return access(path,dict(op='commit',token=case['token'],choice='hold',delay=delay))
                except ValueError as e:
                    self.assertIn('already been frozen',str(e))
            with ThreadPoolExecutor(2) as pool:
                winners = list(filter(None,pool.map(attempt,[0,7])))
            self.assertEqual(len(winners),1)
            self.assertEqual(winners[0],access(path,dict(op='reopen',token=case['token'])))
