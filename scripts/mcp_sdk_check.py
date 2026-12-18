"""Independent offline interoperability check. Requires mcp==1.30.0 only here."""
import argparse
import asyncio
from datetime import timedelta
from importlib.metadata import version
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import McpError


def expect(ok):
    if not ok:
        raise ValueError()


async def check(policy, source, period):
    expect(version('mcp') == '1.30.0')
    launch = StdioServerParameters(
        command='/usr/bin/env', args=['-i', sys.executable, '-E', '-S', '-B', '-m',
                                      'connected', 'mcp', '--policy', str(policy.absolute())],
        cwd=Path(__file__).resolve().parents[1])
    async with stdio_client(launch) as (reader, writer):
        async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=30)) as session:
            hello = await session.initialize()
            expect(hello.protocolVersion == '2025-11-25')
            tools = [item.name for item in (await session.list_tools()).tools]
            expect(tools == ['list_sources', 'prepare_spend_review', 'get_spend_review'])
            sources = await session.call_tool('list_sources', {})
            expect(not sources.isError and any(s['source'] == source and s['period'] == period
                                               for s in sources.structuredContent['sources']))
            prepared = await session.call_tool('prepare_spend_review', dict(source=source, period=period))
            expect(not prepared.isError)
            review = prepared.structuredContent
            expect(review['source'] == source and review['period'] == period)
            fetched = await session.call_tool('get_spend_review', {'review_id': review['review_id']})
            expect(not fetched.isError and fetched.structuredContent == review)
            expect(json.loads(fetched.content[0].text) == review)
            for name, args, code in [('list_sources', {'extra': 1}, 'invalid_arguments'),
                                     ('get_spend_review', {'review_id': '0' * 32}, 'unavailable')]:
                denied = await session.call_tool(name, args)
                expect(denied.isError and denied.structuredContent['code'] == code)
            try:
                await session.call_tool('unknown', {})
            except McpError as exc:
                expect(exc.error.code == -32602)
            else:
                raise ValueError()
            print(json.dumps({'sdk': version('mcp'), 'protocol': hello.protocolVersion,
                              'tools': tools, 'round_trip_equal': True, 'typed_errors': 3,
                              'status': review['status'], 'headline': review['headline']}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--policy', type=Path, required=True)
    parser.add_argument('--source', required=True)
    parser.add_argument('--period', required=True)
    args = parser.parse_args()
    try:
        asyncio.run(check(args.policy, args.source, args.period))
    except Exception:
        sys.exit('SDK check failed. Verify SDK version, source, policy and period.')
