"""Offline budget risk diagnostics. Never modifies the incumbent."""
import json
from pathlib import Path

from lab.protocol import digest
from .policy import assess
from .report import registration


def load_summary():
    """Read locally published results and refuse mismatched protocols."""
    result = json.loads(Path(__file__).with_name('summary.json').read_bytes())
    if result['protocol'] != digest(registration()):
        raise ValueError('Archived risk study uses different source versions')
    return result
