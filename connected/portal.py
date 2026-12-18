"""Workspace is never an agent transport. Only synthetic demos launch a client."""
from pathlib import Path
from tempfile import TemporaryDirectory
import secrets
import time

from evidence.ingest import check
from .client import run
from .examples import fixtures, SAMPLES
from .registry import Registry, TOKEN, matches
from .service import transfer


class Portal:
    def __init__(self, path=None):
        self.operator = Registry(path) if path else None
        self.samples = {}

    def respond(self, data):
        now = time.time()
        self.samples = {k:v for k,v in self.samples.items() if v['expires'] > now}
        operation = data['op']
        if operation == 'example':
            check(set(data) == {'op','source'} and data['source'] in SAMPLES)
            name = data['source']
            with TemporaryDirectory() as tmp:
                path = fixtures(Path(tmp))
                _, review, copy = run(path,name,'2025-05' if name=='may' else '2025-04')
                check(review == copy)
                del review['review_id']
            token = secrets.token_hex(16)
            if len(self.samples) >= 32:
                self.samples.pop(next(iter(self.samples)))
            self.samples[token] = review
            return dict(token=token,review=review,example=True)
        check(operation in ('accept','pair'))
        field = 'token' if operation=='accept' else 'code'
        check(set(data) == {'op',field} and matches(TOKEN,data[field]))
        if operation == 'accept' and data[field] in self.samples:
            return dict(review=self.samples.pop(data[field]),example=True)
        check(self.operator and Registry(self.operator.path).key == self.operator.key)
        return transfer(self.operator.path,operation,data[field])
