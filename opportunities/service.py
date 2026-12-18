"""Evidence-to-offer boundary. Browser requests identify a row, never a price or policy."""
from collections import Counter
from functools import lru_cache
from datetime import date
from pathlib import Path

import shadow
from evidence.ingest import check, loads, money, normalize
from lab.protocol import digest
from operations import utc
from .engine import validate, price, bridge, sensitivity, evaluate
from .fixtures import demo

MAX = 2**53 - 1
GATEWAYS = {('OpenAI','API'), ('Anthropic','Claude Console')}


def micros(value):
    amount, remaining = divmod(money(value), 10**6)
    check(not remaining and amount <= MAX, 'Dashboard requires exact micro-unit precision. Use the evidence CLI.')
    return amount


def analyze(row, t, book, current, alone, *, strict):
    blocked = []
    if (row['provider'], row['product']) not in GATEWAYS:
        blocked.append('No trusted gateway for this product')
    if not row['workflow'] or row['attribution'] not in ('direct','mapped') or not row['owner'] or not row['model']:
        blocked.append('No verified workflow and owner')
    if not row['outcomes'] or not row['requests'] or any(row[k] is None for k in
            ('protected','eligible','duplicates','overlap','retries','failures')):
        blocked.append('Missing call, outcome or eligibility evidence')
    elif (row['requests']>10**9 or row['outcomes']+row['duplicates']+max(row['retries'],row['failures'])>row['requests'] or
          row['eligible']+max(row['retries'],row['failures'])+row['protected']+
          row['duplicates']-row['overlap']>row['requests']):
        blocked.append('Cannot isolate successful, duplicate and retry traffic')
    if not t or not t['independent'] or not alone:
        blocked.append('Needs a complete independent contract')
    if book['currency']!='USD':
        blocked.append('USD repricing unavailable')
    if book['totals']['statement_delta']!='0':
        blocked.append('Usage statement unmatched')
    lag = (date.fromisoformat(current)-date.fromisoformat(book['recorded'][:10])).days
    if not 0<=lag<=7 or (date.fromisoformat(current)-date.fromisoformat(book['end'])).days>7:
        blocked.append('Stale or future evidence')
    if (row['start'],row['end']) != (book['start'],book['end']):
        blocked.append('Partial settlement window')
    if not blocked:
        t=dict(t,days=book['coverage']['days'])
        result=evaluate(row,t,current,strict=strict)
        before=result['plans'][0]['before']
        if before==row['amount']:
            picked=result['pick']
            return dict(result, bridge=bridge(row,t,before),
                        sensitivity=sensitivity(row,t,picked) if picked else {},
                        tested=t['evaluation']['tested'] if t['evaluation'] else None,
                        candidate=t['evaluation']['candidate'] if t['evaluation'] else None,
                        assumptions={k:v for k,v in t.items() if k!='evaluation'})
        blocked.append('Price does not reproduce the full bill')
    return dict(pick=None, reasons=blocked, plans=[], quality=None, projection=None, investigate=False)


def book(data, current, actors=False, *, strict=False):
    """Retain the original pure benchmark. Both external entry points set policy by source."""
    check(isinstance(data,dict) and data.keys()=={'evidence','terms','budget'})
    meta=normalize(data['evidence'])
    terms, budget=data['terms'], data['budget']
    check(isinstance(terms,dict) and terms.keys()<={r['id'] for r in meta['rows']})
    check(budget is None or type(budget) is int and 0<=budget<=MAX)
    for t in terms.values():
        validate(t)
    amount=micros(meta['totals']['amount'])
    def account(r):
        return r['provider'],r['product'],r['account']
    counts=Counter(map(account,meta['rows']))
    original=digest(['inbox-1',meta,terms,budget])
    policy='strict-v1' if strict else 'legacy-v1'
    fingerprint=digest([policy,original]) if strict else original
    for r in meta['rows']:
        r['amount']=micros(r['amount'])
        if not actors:
            r.pop('actor')
        r.update(analyze(r,terms.get(r['id']),meta,current,counts[account(r)]==1,strict=strict))
        r['scope']=digest([meta['workspace'],meta['source'],meta['currency'],account(r),r['project'],r['workflow'],r['model']])
        for group in [*r['plans'],r['projection'] or {},r.get('bridge',{}),r.get('sensitivity',{})]:
            check(all(abs(n)<=MAX for n in group.values() if type(n) is int),
                  'Derived value exceeds exact display precision.')
    meta['rows'].sort(key=lambda r: (-(r['pick'] or {}).get('net',0),-r['amount'],r['id']))
    benefit=sum(r['pick']['net'] for r in meta['rows'] if r['pick'])
    # The old digest can identify a read-only archived receipt. Never use it for a quote.
    if strict:
        meta['legacyFingerprint']=original
    return dict(meta, policy=policy, fingerprint=fingerprint, current=current, amount=amount, budget=budget,
                benefit=benefit, residual=None if budget is None else max(0,amount-benefit-budget))


def offer(r, fingerprint):
    p=r['pick']
    check(p is not None and p in r['plans'], 'No supported change. Check evidence and terms.')
    return dict(scope=r['scope'], evidence=fingerprint, owner=r['owner'], model=r['model'],
                candidate=r['candidate'] if p['routed'] else '', calls=r['requests'],
                protected=r['protected'], routable=p['routed'], duplicates=p['skipped'], overlap=0,
                **{k:p[k] for k in ('action','fallbacks','before','after','fee')})


def handle(path, request, data, simulated):
    op=request['op']
    v=book(data, data['evidence']['end'] if simulated else utc().date().isoformat(),
           op=='actors',strict=not simulated)
    return dispatch(path,request,dict(v,simulated=simulated), original=data)


def dispatch(path,request,v, *, original=None, reviews=None):
    op=request['op']
    if not v['simulated']:
        check(v['recorded'] <= utc().strftime('%Y-%m-%dT%H:%M:%SZ'), 'Record is in the future.')
    if op == 'advice':
        from .recommendation import answers
        return answers(v, request)
    if op == 'trial':
        from .trial import curve
        return curve(v,request)
    if 'selection' in request:
        from .trial import archive, select
        request = dict(request)
        project = archive if op in ('archive', 'archived-follow') else select
        v = project(v,request.pop('selection'))
        if 'recommendation' in v and 'constraints' in request:
            check(request['constraints'] == v['selection']['basis']['constraints'],
                  'Return to the workflow to change the limits.')
    if op in ('archive', 'archived-follow'):
        from shadow.archived import load
        from evidence.follow import compare
        check(request['snapshot'] == [v['fingerprint'],v['current']])
        saved = load(path,v)
        if op == 'archive':
            check(request.keys() == {'op','snapshot'})
            return {'saved':saved}
        request = dict(request)
        if reviews is not None and request.get('scenario') == 'upload':
            return _review(v, request, saved, original, *reviews)
        proposed = request.pop('next', None)
        check(saved and request.keys() == {'op','snapshot','digest','scenario'} |
              ({'raw'} if request.get('scenario') == 'upload' else set()))
        check(saved['digest'] == request['digest'])
        return compare(v, saved['plan'], request['scenario'], request.get('raw'),
                       saved=saved, original=original, proposed=proposed)
    if op in ('plan','follow','choice','overview') or (isinstance(op,str) and op.startswith('bundle-')):
        from .decision import decision
        return decision(path,v,request)
    if 'snapshot' in request:
        request=dict(request)
        check(request.pop('snapshot')==[v['fingerprint'],v['current']])
    if op in ('list','actors'):
        check(set(request)=={'op'})
        return dict(v)
    r=next((r for r in v['rows'] if r['id']==request.get('id')), None)
    check(r is not None)
    if op in ('show','start','resolve','reopen'):
        from evidence.review import investigate
        check(request.keys()==({'op','id'} if op=='show' else {'op','id','version'}))
        return investigate(path,v,r,op,request.get('version'))
    key = r['scope']
    version = digest([v['fingerprint'],r['pick'],r['reasons']])
    fields={'state':set(),'preview':set(),'approve':{'token'},'pause':{'version'},'rollback':{'version'}}
    check(op in fields and request.keys()=={'op','id'}|fields[op])
    if op=='state':
        return shadow.state(path,key,version)
    if op=='preview':
        return shadow.preview(path,offer(r,version))
    if op=='approve':
        return shadow.approve(path,offer(r,version),request['token'])
    return shadow.change(path,key,request['version'],op,version)


def read_bytes(file):
    if file is None:
        return None
    with Path(file).open('rb') as stream:
        raw=stream.read(16_000_001)
    check(len(raw)<=16_000_000,'Input too large for interactive replay.')
    return raw


def source(file):
    return decode(read_bytes(file))


def decode(raw):
    if raw is None:
        return demo()
    data=loads(raw.decode('utf-8'))
    if isinstance(data,dict) and data.get('schema')=='spend-1':
        return dict(evidence=data,terms={},budget=None)
    return data


@lru_cache(maxsize=2)
def snapshot(raw, day, actors):
    # Only validated, read-only views. Re-read bounded input before every operation.
    data=decode(raw)
    view=book(data, data['evidence']['end'] if raw is None else day,actors,strict=raw is not None)
    return dict(view,simulated=raw is None)


def _review(view, request, saved, original, uploads, token):
    """One preview per upload. Recheck today's exact archive on acceptance.

    Retain only the derived comparison in memory until acceptance. An invoice
    with thousands of lines need not travel twice, or be kept on the server.
    """
    from hashlib import sha256
    from secrets import token_hex
    from evidence.follow import compare
    fields = {'op','snapshot','digest','scenario'}
    check(saved and request['digest'] == saved['digest'])
    now = utc()
    guard = (saved['digest'], saved['unchanged'], saved['until'] <= now.timestamp(), now.date())
    previous = uploads.invoices.get(token)
    if 'discard' in request:
        check(request.keys() == fields | {'discard'})
        pending = uploads.reviews.get(token)
        if pending and pending[0] == request['discard']:
            del uploads.reviews[token]
        return {'discarded': True}
    if 'accept' in request:
        check(request.keys() == fields | {'accept'} and token in uploads.reviews)
        key, stamp, result, current = uploads.reviews[token]
        check(key == request['accept'] and stamp == guard)
    else:
        check(fields | {'raw'} <= request.keys() <= fields | {'raw','preview','next'})
        check(type(request.get('preview', False)) is bool)
        result = compare(view, saved['plan'], 'upload', request['raw'], saved=saved,
                         original=original, proposed=request.get('next'))
        current = (result['revision'], result['recorded'], sha256(request['raw'].encode()).digest())
    if previous:
        check(current[0] >= previous[0] and current[1] >= previous[1])
        if current[0] == previous[0] and not result['simulated']:
            check(current == previous)
    if request.get('preview'):
        key = token_hex(24)
        uploads.reviews[token] = key, guard, result, current
        return dict(result, reviewHandle=key)
    uploads.reviews.pop(token, None)
    if 'Different or missing approval receipt' not in result['reasons']:
        uploads.invoices[token] = current
    return result


def query(path, request, file=None, uploads=None):
    if request.get('op') == 'onboard':
        from .onboard import preview
        return preview(path, request, file)
    if request == {'op':'workflow-example'}:
        from evidence.follow import pair
        return pair(strict=True)[0]
    if request.get('op') == 'link':
        from .attribution import link
        check(uploads is not None)
        token, current = request['upload'], request['current']
        uploads.read(token)
        check(token in uploads.pending)
        if current is not None:
            check(current and current != token)
            uploads.read(current)
            check(current in uploads.active)
        try:
            return link(uploads, request)
        except (TypeError, KeyError, ArithmeticError):
            return {'hint':'Check the period and provider totals.'}
        except ValueError as error:
            return {'hint':str(error)}
        finally:
            if current is not None:
                uploads.forget(token)
    if request.get('op') == 'preflight':
        check(uploads is not None and request.keys() == {'op','raw'})
        pre = uploads.preflight(request['raw'])
        # Discover only a matching historical selection. Never return a receipt
        # or any other source's private fields from an upload preview.
        if path and Path(path).is_file():
            from shadow.archived import load
            view = snapshot(uploads.read(pre['upload']), utc().date().isoformat(), False)
            try:
                saved = load(path, view)
            except (ValueError, OSError):
                saved = None
            if saved:
                pre['saved'] = dict(version=saved['version'],
                                    percent=saved.get('selection', {}).get('percent'),
                                    count=len(saved['plan']['items']))
        return pre
    if 'upload' in request:
        check(uploads is not None)
        request = dict(request)
        token = request.pop('upload')
        if request == {'op':'forget'}:
            return uploads.forget(token)
        if request.get('op') == 'discard-quote':
            check(request.keys() == {'op', 'token'} and isinstance(request['token'], str))
            uploads.read(token)
            uploads.quotes.get(token, {}).pop(request['token'], None)
            return {'discarded': True}
        view = snapshot(uploads.read(token),utc().date().isoformat(),request.get('op')=='actors')
        if request['op'] in ('approve', 'bundle-approve', 'bundle-member-approve'):
            request['token'] = uploads.resolve_quote(token, request.get('token'))
        original = decode(uploads.read(token)) if request['op'] == 'archived-follow' else None
        result = dispatch(path,request,view, original=original, reviews=(uploads,token))
        if request['op'] in ('preview', 'bundle-preview', 'bundle-member-preview'):
            result = uploads.bind_quote(token, result)
        uploads.used(token, request['op'])
        return result
    if request.get('op')=='study':
        from risk import load_summary
        return load_summary()
    if request.get('op')=='risk':
        from risk.report import SEEDS, case
        from lab.protocol import HELD_OUT
        seed,company,month=(request[k] for k in ('seed','company','month'))
        check(all(type(n) is int for n in (seed,company,month)))
        check(seed in (*SEEDS,*HELD_OUT) and 0<=company<6 and 1<=month<=12)
        return case(seed,company,month)
    raw = read_bytes(file)
    view=snapshot(raw,utc().date().isoformat(),request.get('op')=='actors')
    return dispatch(path,request,view,
                    original=decode(raw) if request['op'] == 'archived-follow' else None)
