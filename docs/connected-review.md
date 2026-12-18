# Check a bill with an agent

**A finance review in about a minute.** Run `python3 dashboard.py --demo`, open [Workspace](http://127.0.0.1:8765/workspace), then select **Use an agent → Run local example**. No account or API key is needed on a supported POSIX machine. Opening an analysis replaces the current view in that tab. Cancel changes to return to the previous analysis. The example is fictional and comes from a real local client process. To use a spreadsheet instead, choose files or drop the original on Workspace.

Try the question “Will our teams exceed April’s allowance at this pace?” No text is sent to a model by this app. The host selects a source, calls a tool and reads the result. The terminal demonstration is `python3 -m connected demo`.

* Two workspaces used 5,600 credits through April 14 UTC. April 15 is the exclusive cutoff. The previous seven days averaged 280 credits per day and the latest seven averaged 520. Continuing at 520 for 16 days gives 13,920 credits. Only the 1,920 above the 12,000 pool incur the extra $0.06 per credit, or **$115.20 before tax**. At the cycle average of 400 the overage is zero. No subscription total, workflow, personal attribution or savings can be inferred.
* Switch to **Missing usage**. One missing day stops the projection. With complete usage but no price the API returns credits only. With a restricted pool, it never subtracts another group’s usage to fill the gap.
* **Linked invoice** uses an operator register. $124.60 plus $81.98 less $6.58 equals $200 in new charges. The $34 opening balance less $19 paid adds $15 to the amount due. **Conflicting invoice** changes the printed key while keeping the dollars identical. No amount is confirmed.
* **Updated usage** is a separate May source at revision 2. Fourteen days at 360 credits predict 11,160 credits across 31 days and zero overage. An export job supplies the revision. This click does not fetch data from a provider.

## Choose a delivery path

| Path | Input and scope | Result |
|---|---|---|
| Workspace | Local files, manual entries and explicit answers | Full review, corrections, workflow evidence where supported |
| Forecast CLI | One plan and daily CSV | Existing credit forecast and JSON report |
| Existing workspace reader | Admin-configured daily aggregate credit reader | Existing sync and explicit polling remain separate. Tests use recorded pages |
| Agent source | Private, fixed local file checked on each request | New analysis after a complete higher revision, no file chooser |
| Producer pipe | One trusted local export process and full replacement snapshots | Short-lived review for the authorized host |
| MCP | Local stdio and the same service as CLI | List aliases, prepare a preview and get the redacted result |

See the [protocol, exact limits and optional SDK check](agent-protocol.md) and [v1 wire schemas](connected-v1.json). The schema describes the outer envelope. Tool discovery returns each input and output schema. The typed readers also validate nested records, totals and permissions. Run `python3 -m unittest discover -s tests -p 'test_connected*.py'` to exercise local integration. No agent-managed connector, automatic polling, model, payment or remote notification is installed. A human or an existing trusted export process must deliver the source.

## Configure a private example

On macOS or Linux, use an isolated operator account and a trusted checkout. Never put the policy or input directory inside the repository. An external host may send every tool result to a model. Do not attach an external host without approval for those disclosures.

```sh
scratch="$(mktemp -d)"
python3 -m connected examples "$scratch/demo"
policy="$scratch/demo/policy.json"
python3 -m connected list --policy "$policy"
python3 -m connected prepare --policy "$policy" --source april --period 2025-04 --budget 100
```

This USD scenario compares **overage only** to $100. For a checked USD statement it compares **current charges only**. Comparisons use the displayed dollar estimate rounded to cents. They never set a limit. The default host receives aggregate facts, not the original export. Use neutral source aliases. Anyone able to invoke the host can request any registered source within its launch policy.

For a tab handoff, send the 32-character review ID privately on standard input to `python3 -m connected pair --policy "$policy"`. Supply just the ID followed by a newline. Start `python3 dashboard.py --demo --reviews "$policy"` and give the resulting one-time code to the reviewer outside chat. In Workspace, choose **Use an agent**, paste the code and select **Review imported bill**. Inspect the evidence before opening. No sensitive value belongs in a URL. Each successful exchange rotates or consumes the local grant. A failed, stale or canceled exchange can require a fresh code. The app cannot identify who possessed a valid code before first use.

## Supply an export

A policy is one versioned JSON object in a dedicated owner-only directory (0700). Files must be regular, owner-only (0600), with no symlinks or extra hard links. Use fixed aliases, separate policies and distinct data directories per organization and trust boundary. This example receives one piped bill.

```json
{
  "version": 1,
  "organization": "fictional",
  "sources": {
    "ledger": {
      "kind": "bill",
      "period": "2025-04",
      "workspaces": ["north"],
      "complete_pool": false,
      "metrics": "full"
    }
  }
}
```

Create this as a separate policy before running the next example. A trusted job streams one package directly to the validator. Never put its contents in tool arguments.

```sh
python3 scripts/produce_review.py april.xlsx --kind bill --source ledger --workspace north \
  --through 2025-04-30 --revision 1 |
  python3 -m connected ingest --policy "$policy" --source ledger
```

To use a file instead, specify a simple sibling filename such as `"file": "ledger.json"` in the rule. Have the producer write the complete envelope privately and replace it atomically in that directory. Each source covers one fixed month. Preauthorize next month with another alias. Corrections under the same alias require a higher revision with a nondecreasing through-date. An identical byte retry preserves the snapshot. A change to the policy bytes invalidates prior handles. A withdrawal or invalid file can prevent review of previous amounts. Send a complete valid correction, never just a delta. Revision order and SHA-256 integrity cannot authenticate an issuer or detect a deliberately incomplete but plausible export.

| Kind | Required payload |
|---|---|
| `bill` | One workspace, base64 bytes and their SHA-256. The producer accepts a direct CSV, TSV, XLSX, JSON or JSON Lines bill. Service coverage must fit the requested month and cutoff. The shared ordinary reader handles charges, components and disputes. Only the trusted pipe or file carries raw bytes |
| `credits` | A list of workspaces, each with complete UTC daily `days` or ordered recorded `pages`. See generated april.json. For estimates provide calendar cycle start and end, included credits, recent days, USD price per extra credit and a complete pool assertion. `usage` disclosure limits results to usage. Use `complete_pool: false` when contract coverage is uncertain |
| `spend` | One [spend-1](evidence.md) object matching the approved workspace, revision and covered dates. End is exclusive. Costs are reported, never added to invoice charges |

A bill rule can include a `crosswalk` array. See generated policy.json. Each direct row supplies issuer, account, revision, period, currency, invoice_id, invoice_number and provenance. Optional entity and workspace must match. No endpoint may be reused. A workbook may supply local evidence but cannot grant itself operator authority. An exact scoped workbook reference, an operator assertion and a human choice have different authority. A human can compare supported lines for review. No choice fixes a conflict or saves an invoice mapping.

## How the boundary works

The operator controls sources, metrics, workspace memberships and period. The client knows only public aliases. The CLI and stdio server call the same service. That service validates the policy and input, routes to the existing daily reader and forecast, ordinary statement reader or spend validator, and stores a minimized projection. No model interprets a cell. The portal exchanges short-lived capabilities with the human tab via same-origin loopback POST. MCP has no network listener.

* A policy is limited to 64 KB and 32 sources, with at most 32 approved workspaces per credit pool. A package is at most 22,000,000 bytes. Ordinary billing files remain subject to the smaller file, archive, complexity and row limits. No OCR, image inference, formula evaluation or macro execution. Export a literal-value table when a document cannot be interpreted.
* Review IDs last at most 15 minutes. The owner-only SQLite sidecar retains redacted summaries for up to one hour of access, up to 64 active handles, revision fingerprints and a rolling 100-event audit of timestamps and action types. Expiry denies access immediately and physical cleanup is lazy on subsequent successful transactions. The file itself remains operator managed. The app does not promise forensic erasure.
* Stop callers and remove the source from the policy to revoke future access. Before removing a rule, `python3 -m connected forget --policy "$policy" --source ledger` discards the summary and grants but retains the revision watermark. A registered file can be read again. An already visible or copied result cannot be recalled. Close tabs and remove your own disposable directory after testing.
* The local OS account, installed software, secure path ancestors, normal clock and upstream producer are trusted. The service rechecks file and policy commitments before commit. A filesystem and SQLite cannot form a single atomic transaction. The code cannot prevent same-user process access, theft of unused bearer codes or policy substitution by an operator. It does not provide enterprise SSO, per-person identity proof, process isolation or hostile multi-tenant hosting.
* A trusted exporter must scope unlabeled bills and remove prompts, secrets and personal data. Recognized conflicting workspace columns are refused. No classifier can prove a novel field is harmless. Never authorize overlapping aggregates across policies or unrelated workspaces which could be differenced. Forbid model access to local files, terminal, environment and the operator channel. Repeated snapshots may reveal changes. The built-in demo uses public fictional data only.

See [evaluation results and coverage limits](connected-evaluation.md) before using unfamiliar layouts.
