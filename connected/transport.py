"""MCP 2025-11-25 stdio. A cancellable, single-flight process per tool invocation."""
from collections import deque
import json
import os
from pathlib import Path
import select
import subprocess
import sys
from time import monotonic

from evidence.ingest import check, code, loads
from .registry import ALIAS, BUDGET, PERIOD, TOKEN, Registry, matches

VERSION = '2025-11-25'
MAX_INPUT = 8192
MAX_OUTPUT = 65536
TIMEOUT = 25
FIELDS = {
    'list_sources': {},
    'prepare_spend_review': {'source': ALIAS, 'period': PERIOD, 'budget': BUDGET},
    'get_spend_review': {'review_id': TOKEN},
}
DESCRIPTIONS = {
    'list_sources': 'List approved aliases, months and evidence coverage. Keep scopes separate.',
    'prepare_spend_review': 'Preview one approved month. Optional budget is a USD decimal string. '
                            'Does not approve or pay a bill.',
    'get_spend_review': 'Recheck an unexpired preview under the same authorization.',
}


def record(**fields):
    return {'type': 'object', 'properties': fields, 'required': list(fields),
            'additionalProperties': False}


TEXT = {'type': 'string'}
NUMBER = {'type': 'integer'}
SOURCE = record(source=TEXT, kind=TEXT, period=TEXT, metrics=TEXT, coverage=TEXT,
                revision={'type': ['integer', 'null']}, through={'type': ['string', 'null']})
DISCOVERY = record(version={'const': 1}, sources={'type': 'array', 'items': SOURCE})
REVIEW = record(
    version={'const': 1}, review_id=TEXT, source=TEXT, period=TEXT, revision=NUMBER,
    through=TEXT, kind=TEXT, expires=NUMBER, status=TEXT, headline=TEXT, caption=TEXT,
    detail=TEXT, action=TEXT, facts={'type': 'array', 'items': TEXT},
    metrics={'type': 'object', 'additionalProperties': record(value=TEXT, unit=TEXT, authority=TEXT)},
    rows={'type': 'array', 'items': record(label=TEXT, value=TEXT)})


def tool(name, fields):
    properties = {key: {'type': 'string', 'pattern': '^' + pattern.pattern + '$'}
                  for key, pattern in fields.items()}
    return {'name': name, 'description': DESCRIPTIONS[name],
            'annotations': {'readOnlyHint': True, 'openWorldHint': False},
            'outputSchema': DISCOVERY if name == 'list_sources' else REVIEW,
            'inputSchema': {'type': 'object', 'properties': properties,
                            'required': [key for key in fields if key != 'budget'],
                            'additionalProperties': False}}


TOOLS = [tool(name, fields) for name, fields in FIELDS.items()]


def valid_arguments(name, args):
    fields = FIELDS[name]
    return (isinstance(args, dict) and fields.keys() - {'budget'} <= args.keys() <= fields.keys()
            and all(matches(fields[key], value) for key, value in args.items()))


def encode(obj):
    return json.dumps(obj, separators=(',', ':'), allow_nan=False).encode() + b'\n'


def respond(rid, **body):
    raw = encode({'jsonrpc': '2.0', 'id': rid, **body})
    if len(raw) > MAX_OUTPUT:
        return error(rid, -32603, 'Result too large')
    sys.stdout.buffer.write(raw)
    sys.stdout.buffer.flush()


def error(rid, number, message):
    respond(rid, error={'code': number, 'message': message})


def result(rid, obj, failure=False):
    respond(rid, result={'isError': failure, 'structuredContent': obj,
                         'content': [{'type': 'text', 'text': encode(obj).decode().strip()}]})


def unavailable(rid):
    result(rid, {'code': 'unavailable', 'message':
                 'Check approved sources, revision and expiry with the operator.'}, True)


def valid_id(value):
    if type(value) is int:
        return abs(value) < 2**53
    try:
        code(value)
        return True
    except ValueError:
        return False


def worker(policy):
    """Private pipe. Only return the service's model-safe projection."""
    from .service import call
    key, name, args = loads(sys.stdin.buffer.readline(MAX_INPUT))
    check(valid_arguments(name, args))
    check(Registry(policy).key == key)
    output = call(policy, name, args)
    schema = DISCOVERY if name == 'list_sources' else REVIEW
    check(output.keys() == schema['properties'].keys())
    check(Registry(policy).key == key)
    raw = encode(output)
    check(len(raw) <= MAX_OUTPUT)
    sys.stdout.buffer.write(raw)


class Session:
    def __init__(self, policy):
        self.registry = Registry(policy)
        self.phase = 'new'
        self.calls = deque()
        self.process = None

    def stop(self):
        if self.process:
            with self.process as child:
                if child.poll() is None:
                    child.kill()
            self.process = None

    def start(self, rid, name, args):
        if self.process:
            return error(rid, -32001, 'Busy. Retry after the active review.')
        now = monotonic()
        while self.calls and now - self.calls[0] >= 60:
            self.calls.popleft()
        if len(self.calls) >= 60:
            return error(rid, -32002, 'Wait a minute before retrying.')
        self.calls.append(now)
        self.pending = rid
        self.deadline = now + TIMEOUT
        self.output = bytearray()
        self.process = subprocess.Popen(
            [sys.executable, '-E', '-S', '-B', '-m', 'connected.transport', str(self.registry.path)],
            env={}, cwd=Path(__file__).resolve().parents[1],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.process.stdin.write(encode([self.registry.key, name, args]))
        self.process.stdin.close()

    def finish(self):
        data = os.read(self.process.stdout.fileno(), MAX_OUTPUT)
        self.output.extend(data)
        if data and len(self.output) <= MAX_OUTPUT:
            return
        self.stop()
        try:
            check(len(self.output) <= MAX_OUTPUT)
            answer = loads(self.output)
            check(isinstance(answer, dict) and answer.get('version') == 1)
            check(Registry(self.registry.path).key == self.registry.key)
        except Exception:
            return unavailable(self.pending)
        result(self.pending, answer)

    def receive(self, raw):
        try:
            msg = loads(raw.decode('utf-8'))
        except ValueError:
            return error(None, -32700, 'Parse error')
        if (not isinstance(msg, dict) or msg.get('jsonrpc') != '2.0'
                or not isinstance(msg.get('method'), str)
                or msg.keys() - {'jsonrpc', 'id', 'method', 'params'}):
            return error(None, -32600, 'Invalid request')
        method, params = msg['method'], msg.get('params', {})
        if 'id' not in msg:
            if not isinstance(params, dict) or not isinstance(params.pop('_meta', {}), dict):
                return
            if method == 'notifications/initialized' and self.phase == 'starting' and not params:
                self.phase = 'ready'
            if (method == 'notifications/cancelled' and self.process
                    and params.keys() <= {'requestId', 'reason'}
                    and isinstance(params.get('reason', ''), str)
                    and valid_id(params.get('requestId')) and params['requestId'] == self.pending):
                self.stop()
            return
        rid = msg['id']
        if not valid_id(rid) or (self.process and rid == self.pending):
            return error(None, -32600, 'Invalid request ID')
        try:
            check(isinstance(params, dict) and isinstance(params.pop('_meta', {}), dict))
            if method == 'ping':
                check(not params)
                return respond(rid, result={})
            if method == 'initialize':
                check(self.phase == 'new' and isinstance(params.get('protocolVersion'), str))
                check(isinstance(params.get('capabilities'), dict))
                info = params.get('clientInfo')
                check(isinstance(info, dict) and all(isinstance(info.get(k), str)
                                                    for k in ('name', 'version')))
                self.phase = 'starting'
                return respond(rid, result={'protocolVersion': VERSION, 'capabilities': {'tools': {}},
                                            'serverInfo': {'name': 'yawn.spend', 'version': '1.0'}})
            if self.phase != 'ready':
                return error(rid, -32000, 'Initialize with MCP 2025-11-25 first.')
            if method == 'tools/list':
                check(not params)
                return respond(rid, result={'tools': TOOLS})
            if method != 'tools/call':
                return error(rid, -32601, 'Method not found')
            name, args = params.get('name'), params.get('arguments', {})
            check(params.keys() <= {'name', 'arguments'} and isinstance(args, dict))
            check(isinstance(name, str) and name in FIELDS)
            if not valid_arguments(name, args):
                return result(rid, {'code': 'invalid_arguments', 'message':
                                    'Use only fields and formats from tools/list.'}, True)
            self.start(rid, name, args)
        except ValueError:
            error(rid, -32602, 'Invalid parameters or unknown tool')


def serve(policy: Path):
    session = Session(policy)
    buffer = b''
    reader = sys.stdin.buffer
    try:
        while True:
            active = session.process
            wait = max(0, session.deadline - monotonic()) if active else None
            inputs = [reader, active.stdout] if active else [reader]
            ready, _, _ = select.select(inputs, [], [], wait)
            if active and monotonic() >= session.deadline:
                session.stop()
                error(session.pending, -32003, 'Review timed out.')
            if reader in ready:
                chunk = os.read(reader.fileno(), MAX_INPUT)
                if not chunk:
                    return
                *lines, buffer = (buffer + chunk).split(b'\n')
                for line in lines:
                    if len(line) >= MAX_INPUT:
                        return error(None, -32600, 'Request too large')
                    session.receive(line)
                if len(buffer) >= MAX_INPUT:
                    return error(None, -32600, 'Request too large')
            if active and active is session.process and active.stdout in ready:
                session.finish()
    except OSError:
        return
    finally:
        session.stop()


if __name__ == '__main__':
    try:
        worker(Path(sys.argv[1]))
    except Exception:
        sys.exit(1)
