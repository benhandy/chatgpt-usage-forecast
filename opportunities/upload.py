"""Small process-local pool of validated evidence. No filenames or path resolution."""
from collections import OrderedDict
import secrets
from time import monotonic

from evidence.ingest import check


class Uploads:
    def __init__(self):
        self.slots = OrderedDict()

    def read(self, token):
        check(isinstance(token, str) and token in self.slots)
        stamp, raw = self.slots[token]
        if monotonic() - stamp > 3600:
            del self.slots[token]
            raise ValueError('Import expired.')
        self.slots.move_to_end(token)
        return raw

    def preflight(self, raw):
        from .service import snapshot, dispatch, utc
        check(isinstance(raw, str))
        content = raw.encode('utf-8')
        check(0 < len(content) <= 16_000_000)
        v = snapshot(content, utc().date().isoformat(), False)
        dispatch(None, {'op':'list'}, v)
        key = secrets.token_urlsafe(32)
        self.slots[key] = (monotonic(), content)
        while len(self.slots) > 3:
            self.slots.popitem(last=False)
        return dict(upload=key, records=len(v['rows']),
                    eligible=sum(r['pick'] is not None for r in v['rows']),
                    owned=sum(r['amount'] for r in v['rows'] if r['owner']),
                    stale=any('Stale or future evidence' in r['reasons'] for r in v['rows']),
                    **{k:v[k] for k in ('amount','currency','coverage','totals','start','end','recorded','revision')})

    def forget(self, token):
        from .service import snapshot
        check(isinstance(token, str))
        self.slots.pop(token, None)
        snapshot.cache_clear()
        return {'removed':True}
