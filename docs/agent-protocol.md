# Check a month over a local pipe

**Before connecting a host**, decide who may see the source aliases, dates, review IDs and financial summaries. An agent host can forward both inputs and results to its model or logs. Start with a dedicated local user, synthetic data and a narrow policy. Keep the checkout, policy and private store out of the agent's file and terminal tools. Disable unrelated tools and retain human confirmation for each call. Local processes running as the operator can bypass these restrictions.

## Try it offline

From the trusted checkout on macOS or Linux, run `python3 -m connected demo`. This launches a real stdio server for synthetic reviews, without contacting an AI service. To inspect one full result and test cancellation, use a disposable directory.

```sh
scratch="$(mktemp -d)"
python3 -m connected examples "$scratch/demo"
python3 -m connected.client --policy "$scratch/demo/policy.json" --source april --period 2025-04 --probe
```

The local client requests discovery, prepares a preview and checks that retrieval returns the same review. Its optional probe cancels a separate request, pings the server and checks rejection of a missing handle. The client prints authorized data to your terminal. Keep the output private. Stop the process and remove the disposable directory when finished.

| Component | Compatibility and verification |
|---|---|
| Local server and independent client 1.0 | Python 3.10+ standard library on POSIX. Tested on macOS with Python 3.13.2. |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | Optional independent test with `mcp==1.30.0`. Checks discovery, three tool calls, output schemas, matching summaries and three errors against the actual CLI. |
| MCP protocol | Pinned to `2025-11-25` over stdio. No HTTP endpoint, proxy, remote authentication or push notifications. |
| VS Code with Copilot | Configuration example only. No live host or model exercised. Requires a host that supports this protocol revision. |

For an independent check, use a disposable Python environment with `mcp==1.30.0` already installed. The SDK runs only in the test client.

```sh
python3 scripts/mcp_sdk_check.py --policy "$scratch/demo/policy.json" --source april --period 2025-04
python3 -m unittest discover -s tests -p test_connected_transport.py
```

The pinned [lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle), [stdio framing](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), [tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) and [cancellation](https://modelcontextprotocol.io/specification/2025-11-25/basic/utilities/cancellation) match the tested SDK's initialization handshake. At implementation time, the current [tools](https://modelcontextprotocol.io/specification/latest/server/tools) and [transport](https://modelcontextprotocol.io/specification/latest/basic/transports) pages referred to the 2026-07-28 revision. That revision uses [per-request metadata and discovery](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning). This server only implements the earlier handshake.

## Protocol and scope

The operator launches `python3 -E -S -B -m connected mcp --policy PATH` from the trusted checkout. The client sends `initialize`, verifies the negotiated version, sends `notifications/initialized` and discovers the fixed input and output schemas via `tools/list`. Each tool takes one closed object. These examples show the `params` of `tools/call`. Replace the last ID with the value returned by preparation.

```json
{"name":"list_sources","arguments":{}}
```
```json
{"name":"prepare_spend_review","arguments":{"source":"april","period":"2025-04","budget":"100.00"}}
```
```json
{"name":"get_spend_review","arguments":{"review_id":"0123456789abcdef0123456789abcdef"}}
```

* Discovery returns version 1 and up to 32 approved sources. Each contains an alias, month, kind, metric scope, revision, through-date and coverage statement. Unavailable evidence can have null revision and date. The operator asserts coverage. Separate aliases must stay separate.
* Preparation accepts one listed alias (1–32 lowercase letters, digits or hyphens, starting with a letter), its `YYYY-MM` period and an optional nonnegative USD decimal string (up to 12 whole digits and two fractional places). Budget comparison applies only to supported overage or checked USD charges.
* Retrieval accepts only the 32-character lowercase hex review ID. Keep it private. Access requires the launch policy and an unexpired, current source. Restart after a policy edit. The review ID alone cannot pair a browser.
* Success returns the same version 1 object in `structuredContent` and JSON text. Reviews carry the ID, source, period, kind, revision, through-date, Unix expiry in seconds, status, headline, caption, detail, action, facts, display rows and metrics. Each metric has a decimal string, unit and authority. A missing metric is unknown. Use the status and facts with the headline. A projection is a scenario. A checked charge can differ from the payable balance. No tool accepts a document, policy, path, credential or payment instruction.

## Failure and cancellation

UTF-8 JSON-RPC 2.0 uses one line per message. The server limits requests to 8,192 bytes and replies to 65,536 bytes including the newline. An oversized input ends the session. Use unique integer IDs within JavaScript's safe range or short non-sensitive identifiers of at most 64 characters. The server starts at most 60 tool operations per rolling minute per session, one at a time. A worker has 25 seconds. The supplied clients wait up to 30 seconds per request.

| Signal | Meaning and recovery |
|---|---|
| `isError: true`, `code: invalid_arguments` | Recheck the advertised input schema. |
| `isError: true`, `code: unavailable` | Check source authorization, scope, revision, expiry and terms locally. This deliberately conceals existence and exception details. |
| JSON-RPC −32700, −32600, −32601, −32602, −32603 | Parse failure, invalid request, unknown method, bad parameters or unknown tool, oversized result respectively. |
| JSON-RPC −32000, −32001, −32002, −32003 | Initialize first, wait for the current operation, retry after one minute, or check for a timeout respectively. |

To cancel an active tool request with ID 7, send the following line.

```json
{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":7}}
```

The server terminates the matching worker and suppresses its pending reply. Ignore a reply that crossed the cancellation in transit. A completed cache or audit transaction can remain until cleanup. Cancellation cannot accept a review or change a payment. Closing stdin ends the session and stops outstanding work.

## Optional host configuration

Use a dedicated, approved profile on a trusted machine. Follow the [VS Code Copilot configuration reference](https://code.visualstudio.com/docs/copilot/reference/mcp-configuration) for the **user** `$COPILOT_HOME/mcp-config.json` location, where `cwd` is supported. This configuration can make the server available across that profile's workspaces. Replace all sample absolute paths locally and review the launch command before enabling it. The [MCP security guidance](https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices) discusses risks of proxying local commands. Use a direct child process, a cleared environment and a fixed, reviewed checkout.

```json
{
  "mcpServers": {
    "yawn-spend": {
      "type": "stdio",
      "cwd": "/absolute/path/to/yawn.spend",
      "command": "/usr/bin/env",
      "args": ["-i", "/absolute/path/to/python3", "-E", "-S", "-B", "-m", "connected", "mcp", "--policy", "/private/example/policy.json"],
      "tools": ["list_sources", "prepare_spend_review", "get_spend_review"]
    }
  }
}
```

Remove this entry and stop the server to disconnect the host. Previously forwarded summaries can remain in external history or logs.
