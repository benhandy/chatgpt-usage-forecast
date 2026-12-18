"""Small independent MCP client for this local server. No SDK, network or model."""
import argparse
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
from time import monotonic

PROTOCOL = '2025-11-25'
TOOLS = {'list_sources', 'prepare_spend_review', 'get_spend_review'}


class ReviewError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def require(condition):
    if not condition:
        raise ReviewError('invalid_response')


class Client:
    """Launch only the trusted local checkout with the operator's policy."""
    def __init__(self, policy):
        self.policy = Path(policy).absolute()
        self.sequence = 0
        self.cancelled = None
        self.buffer = b''
        self.received = 0

    def __enter__(self):
        self.proc = subprocess.Popen(
            [sys.executable, '-E', '-S', '-B', '-m', 'connected', 'mcp', '--policy', str(self.policy)],
            env={}, cwd=Path(__file__).resolve().parents[1],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            info = self.request('initialize', {'protocolVersion': PROTOCOL, 'capabilities': {},
                                              'clientInfo': {'name': 'offline', 'version': '1.0'}})
            require(info.get('protocolVersion') == PROTOCOL and 'tools' in info['capabilities'])
            self.send('notifications/initialized', {})
            methods = self.request('tools/list', {})['tools']
            require(len(methods) == 3 and {item['name'] for item in methods} == TOOLS)
            return self
        except BaseException:
            self.close()
            raise

    def __exit__(self, *exc):
        self.close()

    def close(self):
        with self.proc:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def send(self, method, params, rid=None):
        msg = {'jsonrpc': '2.0', 'method': method, 'params': params}
        if rid is not None:
            msg['id'] = rid
        raw = json.dumps(msg, separators=(',', ':'), allow_nan=False).encode() + b'\n'
        if len(raw) > 8192:
            raise ReviewError('invalid_arguments')
        self.proc.stdin.write(raw)
        self.proc.stdin.flush()

    def read(self, rid, deadline):
        while b'\n' not in self.buffer:
            remaining = deadline - monotonic()
            if remaining <= 0 or not select.select([self.proc.stdout], [], [], remaining)[0]:
                raise ReviewError('timeout')
            chunk = os.read(self.proc.stdout.fileno(), 65536 - len(self.buffer))
            if not chunk:
                raise ReviewError('connection_closed')
            self.buffer += chunk
            self.received += len(chunk)
        line, self.buffer = self.buffer.split(b'\n', 1)
        msg = json.loads(line.decode('utf-8'))
        if self.cancelled is not None and msg['id'] == self.cancelled:
            # A completed response may have crossed our cancellation.
            self.cancelled = None
            return self.read(rid, deadline)
        require(msg['jsonrpc'] == '2.0' and msg['id'] == rid)
        if 'error' in msg:
            number = msg['error']['code']
            require(type(number) is int)
            raise ReviewError(number)
        return msg['result']

    def cancel(self):
        self.cancelled = self.sequence
        self.send('notifications/cancelled', {'requestId': self.sequence})

    def request(self, method, params):
        self.sequence += 1
        self.send(method, params, self.sequence)
        try:
            return self.read(self.sequence, monotonic() + 30)
        except (ReviewError, KeyboardInterrupt) as exc:
            if method != 'initialize' and (isinstance(exc, KeyboardInterrupt) or exc.code == 'timeout'):
                self.cancel()
            raise

    def call(self, name, arguments):
        answer = self.request('tools/call', {'name': name, 'arguments': arguments})
        result = answer['structuredContent']
        require(isinstance(result, dict) and json.loads(answer['content'][0]['text']) == result)
        if answer['isError']:
            require(result.get('code') in ('invalid_arguments', 'unavailable'))
            raise ReviewError(result['code'])
        require(result.get('version') == 1)
        return result

    def probe(self):
        """Cancel one live request, check the same session responds and test refusal."""
        self.sequence += 1
        self.send('tools/call', {'name': 'list_sources', 'arguments': {}}, self.sequence)
        self.cancel()
        require(self.request('ping', {}) == {})
        try:
            self.call('get_spend_review', {'review_id': '0' * 32})
        except ReviewError as exc:
            if exc.code == 'unavailable':
                return
            raise
        raise ReviewError('unexpected_access')


def run(policy: Path, source: str, period: str) -> tuple[dict, dict, dict]:
    if (not re.fullmatch('[a-z][a-z0-9-]{0,31}', source)
            or not re.fullmatch('[0-9]{4}-(?:0[1-9]|1[0-2])', period)):
        raise ReviewError('invalid_arguments')
    with Client(policy) as client:
        discovery = client.call('list_sources', {})
        prepared = client.call('prepare_spend_review', {'source': source, 'period': period})
        require(prepared['source'] == source and prepared['period'] == period)
        require(re.fullmatch('[0-9a-f]{32}', prepared['review_id']))
        current = client.call('get_spend_review', {'review_id': prepared['review_id']})
        require(current == prepared)
        return discovery, prepared, current


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--policy', type=Path, required=True)
    parser.add_argument('--source', required=True)
    parser.add_argument('--period', required=True)
    parser.add_argument('--probe', action='store_true')
    args = parser.parse_args()
    try:
        if args.probe:
            with Client(args.policy) as session:
                session.probe()
            print('Cancellation, ping and unavailable review checked.', file=sys.stderr)
        sources, review, _ = run(args.policy, args.source, args.period)
        print(json.dumps({'protocol': PROTOCOL, 'sources': sources['sources'],
                          'review': review, 'retrieved_same_review': True}, indent=2))
    except ReviewError as exc:
        sys.exit(json.dumps({'error': exc.code}))
    except Exception:
        sys.exit('Local review unavailable.')
