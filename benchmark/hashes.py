"""Stable digests use POSIX relative paths and exact file contents."""
import hashlib
import json
from pathlib import Path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


def digest(data):
    return sha(encode(data))


def source_hash(root):
    root = Path(root)
    return digest({p.relative_to(root).as_posix(): sha(p.read_bytes())
                   for p in sorted(root.rglob('*.py'))
                   if not any(t.startswith('.') or t in ('__pycache__', 'benchmark', 'node_modules')
                              for t in p.relative_to(root).parts)})
