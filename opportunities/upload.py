"""Small process-local pool of validated evidence. No filenames or path resolution."""
from collections import OrderedDict
import secrets
from time import monotonic

from evidence.ingest import check
from .import_feedback import PreflightError, hint


class Expired(ValueError):
    """The token no longer resolves to a validated source."""


def highlights(view):
    """Only validated workflow labels and aggregates, never accounts or case IDs."""
    from collections import Counter
    totals = Counter()
    strongest = None
    for row in view['rows']:
        if row['workflow']:
            totals[row['workflow']] += row['amount']
        p = row.get('projection') if row['investigate'] else next(
            (p for p in row['plans'] if p['action'] == 'route'), None)
        if p and p['net'] > 0:
            option = (-p['net'], row['workflow'], row['id'])
            if strongest is None or option < strongest:
                strongest = option
    peak = max(totals.values(), default=0)
    leaders = sorted(k for k,v in totals.items() if peak and v == peak)
    return dict(largest=leaders[:2], tied=len(leaders), amount=peak,
                candidate=strongest[1] if strongest else None)


class Uploads:
    # The inbox opens a validated preview with list, then overview. Keep these
    # stages separate so a cancelled preview or failed solve cannot evict a
    # working page. Rotate even fully loaded slots: reload can abandon a token.
    CAPACITY = 3
    LIFETIME = 3600

    def __init__(self):
        self.pending = OrderedDict()
        self.opening = OrderedDict()
        self.active = OrderedDict()
        self.quotes = {}
        self.invoices = {}
        self.reviews = {}
        self.pools = (self.pending, self.opening, self.active)

    def expire(self):
        from .service import snapshot
        cutoff = monotonic() - self.LIFETIME
        for pool in self.pools:
            for key, (stamp, _) in list(pool.items()):
                if stamp <= cutoff:
                    del pool[key]
                    self.quotes.pop(key, None)
                    self.invoices.pop(key, None)
                    self.reviews.pop(key, None)
                    snapshot.cache_clear()

    def _store(self, pool, token, entry):
        pool[token] = entry
        if len(pool) > self.CAPACITY:
            from .service import snapshot
            evicted, _ = pool.popitem(last=False)
            self.quotes.pop(evicted, None)
            self.invoices.pop(evicted, None)
            self.reviews.pop(evicted, None)
            snapshot.cache_clear()

    def read(self, token):
        check(isinstance(token, str))
        self.expire()
        for pool in self.pools:
            if token in pool:
                return pool[token][1]
        raise Expired('Import expired.')

    def used(self, token, op):
        """Advance only after successful dispatch, retaining the preflight time."""
        if token in self.active:
            self.active.move_to_end(token)
        elif op == 'overview':
            source = self.opening if token in self.opening else self.pending
            self._store(self.active, token, source.pop(token))
        elif op == 'list' and token in self.pending:
            self._store(self.opening, token, self.pending.pop(token))

    def preflight(self, raw):
        from .service import snapshot, dispatch, utc
        check(isinstance(raw, str))
        if not raw.strip():
            raise PreflightError('The file is empty. Choose a complete spend-1 JSON document.')
        try:
            content = raw.encode('utf-8')
        except UnicodeError:
            raise PreflightError('Save the JSON document as UTF-8 and try again.') from None
        if len(content) > 16_000_000:
            raise PreflightError('The file exceeds 16 MB. Use at most 16,000,000 bytes.')
        if raw.startswith('workspace,'):
            from .attribution import reporting
            try:
                raw = reporting(raw)
            except ValueError as error:
                raise PreflightError(str(error)) from None
            content = raw.encode('utf-8')
            if len(content) > 16_000_000:
                raise PreflightError('The normalized report exceeds 16 MB. Split it into smaller periods.')
        self.expire()
        try:
            v = snapshot(content, utc().date().isoformat(), False)
            dispatch(None, {'op':'list'}, v)
        except (ValueError, TypeError) as error:
            snapshot.cache_clear()
            raise PreflightError(hint(raw, error)) from None
        key = secrets.token_urlsafe(32)
        self._store(self.pending, key, (monotonic(), content))
        return dict(upload=key, highlights=highlights(v), records=len(v['rows']), budget=v['budget'],
                    missing_owner=sum(not r['owner'] for r in v['rows']),
                    eligible=sum(r['pick'] is not None for r in v['rows']),
                    owned=sum(r['amount'] for r in v['rows'] if r['owner']),
                    stale=any('Stale or future evidence' in r['reasons'] for r in v['rows']),
                    **{k:v[k] for k in ('amount','currency','coverage','totals','start','end','recorded','revision')})

    def bind_quote(self, token, result):
        """Expose only an upload-scoped handle. Keep the registry token in memory."""
        handles = self.quotes.setdefault(token, OrderedDict())
        key = secrets.token_hex(24)
        handles[key] = result['token']
        if len(handles) > 64:
            handles.popitem(last=False)
        return dict(result, token=key)

    def resolve_quote(self, token, key):
        handles = self.quotes.get(token, {})
        check(isinstance(key, str) and key in handles, 'Reopen the simulation in this session.')
        return handles[key]

    def forget(self, token):
        from .service import snapshot
        check(isinstance(token, str))
        self.quotes.pop(token, None)
        self.invoices.pop(token, None)
        self.reviews.pop(token, None)
        for pool in self.pools:
            pool.pop(token, None)
        snapshot.cache_clear()
        return {'removed':True}
