"""Frozen experiment registration. No calibration on the evaluation set."""
import hashlib
import json
from pathlib import Path

from .world import DEFAULT

DEMO = 2
DEVELOPMENT = (1,3,13,42)
HELD_OUT = tuple(range(73101,73121))
SCHEMA = 'stress-1'


def canonical(value):
    return json.dumps(value,sort_keys=True,allow_nan=False,separators=(',',':')).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def protocol():
    root = Path(__file__).resolve().parents[1]
    names = ['forecast.py','decisions/optimizer.py']+[
        'lab/'+f+'.py' for f in ('world','contracts','evidence','policy','experiment',
                                  'settlement','forecasting','scoring','protocol')]
    files={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in names}
    return dict(schema=SCHEMA, engine='June allocation / cycle selection v1',
                generator='daily-1', year=2025, controls=DEFAULT, sources=files,
                development=DEVELOPMENT, demo=DEMO, heldOut=HELD_OUT)
