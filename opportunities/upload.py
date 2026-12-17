"""Small process-local pool of validated evidence. No filenames or path resolution."""
from collections import OrderedDict
import secrets
from time import monotonic

from evidence.ingest import check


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
        self.pools = (self.pending, self.opening, self.active)

    def _expire(self):
        from .service import snapshot
        cutoff = monotonic() - self.LIFETIME
        for pool in self.pools:
            for key, (stamp, _) in list(pool.items()):
                if stamp <= cutoff:
                    del pool[key]
                    snapshot.cache_clear()

    def _store(self, pool, token, entry):
        pool[token] = entry
        if len(pool) > self.CAPACITY:
            pool.popitem(last=False)

    def read(self, token):
        check(isinstance(token, str))
        self._expire()
        for pool in self.pools:
            if token in pool:
                return pool[token][1]
        raise ValueError('Import expired.')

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
        content = raw.encode('utf-8')
        check(0 < len(content) <= 16_000_000)
        self._expire()
        v = snapshot(content, utc().date().isoformat(), False)
        dispatch(None, {'op':'list'}, v)
        key = secrets.token_urlsafe(32)
        self._store(self.pending, key, (monotonic(), content))
        return dict(upload=key, records=len(v['rows']),
                    eligible=sum(r['pick'] is not None for r in v['rows']),
                    owned=sum(r['amount'] for r in v['rows'] if r['owner']),
                    stale=any('Stale or future evidence' in r['reasons'] for r in v['rows']),
                    **{k:v[k] for k in ('amount','currency','coverage','totals','start','end','recorded','revision')})

    def forget(self, token):
        from .service import snapshot
        check(isinstance(token, str))
        for pool in self.pools:
            pool.pop(token, None)
        snapshot.cache_clear()
        return {'removed':True}
