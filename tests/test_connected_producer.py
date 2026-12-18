"""A real producer process, a separate receiver and a later independent reader."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from connected.examples import package, save
from evidence.examples import template


@unittest.skipUnless(os.name == 'posix', 'Owner-private store')
class Pipe(unittest.TestCase):
    def test_producer_receipt_and_retry(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            policy = root/'policy.json'
            rule,doc = package('april')
            del rule['file']
            save(policy,dict(version=1,organization='test',sources={'april':rule,
                 'usage':dict(kind='spend',period='2024-11',metrics='full',workspaces=['demo'],complete_pool=False)}))
            for alias,kind,through,body in [('april','credits','2025-04-14',doc['payload']),
                                             ('usage','spend','2024-11-01',template('workflow'))]:
                payload = root/(alias+'.json')
                save(payload,body)
                msg = subprocess.check_output([sys.executable,'-B','scripts/produce_review.py',
                     str(payload),'--source',alias,'--kind',kind,'--through',through,'--revision','1'])
                args = [sys.executable,'-B','-m','connected']
                ready = json.loads(subprocess.check_output(args+['ingest','--source',alias,
                                  '--policy',str(policy)],input=msg))
                returned = subprocess.check_output(args+['get','--policy',str(policy)],
                                                    input=ready['review_id'].encode())
                self.assertEqual(json.loads(returned),ready)
                self.assertNotIn(b'triage',returned)
                if alias == 'april':
                    self.assertEqual(ready['headline'],'$115.20')
