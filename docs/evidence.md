# Importing workflow evidence

Use an isolated, trusted single-user machine. These tools only read local files. The fixtures are fictional. No live provider permissions or response compatibility have been verified.

## Try the reader

Run from the project root. Replace `workflow` with `openai` or `claude` to inspect the other synthetic inputs. Choose an empty private folder so the example never overwrites your data.

```sh
mkdir -p private
python3 -m evidence --template workflow > private/input.json
python3 -m evidence private/input.json
python3 -m evidence private/input.json --export private/spend.json
python3 -m evidence private/input.json --database private/evidence.sqlite
```

Validation prints aggregate totals, row count, revision and dates represented. An export writes a new `spend-1` input file including pseudonyms. The database stores a validated snapshot with resolved mappings and an integrity digest. Both switches are optional, independent operations. Use the generated document as the evidence portion of an opportunity scenario. Quality, prices, ownership permissions and the right to route a workflow cannot be established by the reader alone.

## What each input can show

| Source | Attribution and usage | Money | Decisions |
|---|---|---|---|
| Instrumented workflow | Operator-attested workflow, pseudonym, successful outcomes, protection and duplicate counts | Supplied service charge | Also needs independent terms, attestations and applicable evaluation evidence |
| OpenAI API projection | UTC day and API project only, input and output tokens, cache counts | Costs page, USD | No task, employee or quality inference |
| Claude Console projection | UTC day, workspace and model | Analytics cost, USD | A workspace identifier is a grouping key only |
| Claude Enterprise projection | UTC day, eligible project and model | Analytics cost, USD | Reporting tags cannot grant policy capabilities |
| ChatGPT Enterprise seats | Original workspace credit reader remains separate. Operator imports can preserve seat totals | A contractual charge must be supplied for dollar analysis | No task-level changes |
| Gemini, Cursor and legacy Anthropic costs | [Existing ledger inputs](operations.md) | Charges only | No workflow evidence |

None of these sources supplies a writable limit. For eligible products, [ChatGPT usage limits](https://help.openai.com/en/articles/20001001-manage-usage-limits-and-overages-in-chatgpt-enterprise-and-edu) and [Claude pooled budgets](https://support.claude.com/en/articles/17005973-manage-pooled-group-budgets-on-enterprise-plans) have their own scopes and permissions. Never apply a broad account restriction in place of a workflow rule.

## Operator contract

Use the generated example for spelling and [the validator](../evidence/ingest.py) for exact restrictions. Input is a single complete JSON document, up to 16 MiB via the CLI and 100,000 rows. Unknown columns and duplicate keys are rejected. Missing quantities stay null. Zero indicates an observed zero.

| Key | Meaning |
|---|---|
| schema, workspace, source | Literal `spend-1`, workspace alias and stable source partition. Use a stable source per feed and settlement scope. Increase the revision for later windows and corrections. |
| revision, recorded | Positive monotonically increasing snapshot revision and UTC knowledge time `YYYY-MM-DDTHH:MM:SSZ`. A charge cannot appear before its service interval closes. |
| start, end | Inclusive UTC date and exclusive UTC end date. Use `YYYY-MM-DD`. Optional row bounds narrow this interval. |
| currency, statement | Uppercase three-letter currency. Optional comparable gross usage statement as an exact nonnegative decimal string. Statement delta is statement less recorded charges. No FX. Keep signed adjustments, seats and taxes separate in the existing invoice ledger. |
| rows | Each row needs unique stable `id`, provider, product, account and amount. Amounts use major currency units as decimal strings with up to 12 places. Only actual service charges belong here. Never add an alternate cost estimate or daily subtotals alongside their source rows. |
| project, workflow, team, owner, model | Optional trusted identifiers from the same record or dated mapping. Use pseudonymous operator or role codes for owners. A shared project never establishes individual identity. |
| actor, actor_type | Pair `p-` with person and `svc-` with service, for example `svc-batch7`. Without a trusted mapping, omit the actor and use unknown. |
| unit, units, cached, uncached | Integer native quantities, labelled together. Cached and uncached input can be a subset of all tokens. Do not add capacities from unlike products or units. |
| requests, retries, failures, outcomes | Total attempts, extra attempts, failed attempts and distinct successful business IDs for the window. Count successes once even after retries, as in [the producer example](../evidence/examples.py). Use disjoint ID sets across aggregated rows or withhold rollups. |
| eligible, protected, duplicates, overlap, latency_ms | Routing candidates, excluded attempts, proven redundant calls, shared candidates and redundant calls, and observed p95 milliseconds. Protected traffic cannot be included in either action. An attestation must distinguish real retries from duplicates. |

The source reference is workspace + source + revision + row ID. References should be opaque, stable and resolvable in the operator's own system. Header aliases, account, owner, project and row IDs use 1–64 ASCII letters, digits, dots, underscores or hyphens and start with a letter or digit. Display labels additionally allow internal spaces. Only use pre-approved aliases. The format does not detect all sensitive values disguised as identifiers. Never supply real names, email addresses, keys, headers, message text, tools or arbitrary logs. In particular, an employee directory belongs outside this application.

## Exact allocation

Supply optional `mappings` for a project. Every entry specifies provider, product, account, project, start, end and either a team with optional owner and workflow, or a `basis_points` object keyed by team. Example for a shared project:

```json
{
  "provider": "OpenAI", "product": "API", "account": "org-01",
  "project": "proj-1", "start": "2024-11-01", "end": "2024-12-01",
  "basis_points": {"Support": 7500, "Finance": 2000}
}
```

This leaves 5% unallocated. The assigned target rounds down to trillionths of a currency unit. Assign remaining subunits by largest fractional remainder, then team name. No duplicated tokens or estimated users. A conflicting direct assignment, overlapping rules or charge across a rule boundary requires a corrected snapshot. Direct, mapped, allocated and unassigned labels describe provenance. Unallocated dollars are charges with no team or the undistributed remainder. Coverage counts days represented by at least one record. An operator must still confirm completeness for each account and workflow. Do not fabricate a zero to fill a missing date.

## Provider projections

Use the two templates to prepare a restricted metadata projection locally. Both pages must be for the same account, product, scope, filters and complete UTC days. Join all pages first, confirm completeness and retain only terminal pagination state. At least one record per day is required on each side. Missing days, repeated dimensions and unpriced usage stop import. A cost without usage is retained with unknown quantities. Exact grouping equality is required for any join. Do not mix aggregates and subtotals or use separate views to infer identities.

- **OpenAI** uses the [completions usage](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/completions/) and [Costs](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs) project groupings. Restrict files to comparable completion workloads. Retain project only, numeric UTC second bounds, observed token breakdowns, request count and USD amount. Numeric JSON costs are parsed as decimals. Input includes cached input. Do not add cache counts again.
- **Claude** uses [current analytics](https://platform.claude.com/docs/en/manage-claude/usage-cost-analytics-api) usage and cost rows grouped by model plus `workspace_id` for Console or `claude_project_id` for Enterprise with project access. Supply midnight UTC bounds ending in `Z`. Omit unused dimensions and any actor objects. The [analytics cost reference](https://platform.claude.com/docs/en/api/beta/organization/analytics/cost) defines `cost.amount` in fractional cents, post-discount and before credits. Divide by 100 exactly. Ignore list amount when billing. This format is distinct from the legacy Anthropic ledger reader.

## Retention and revisions

Replaying the same latest snapshot is idempotent. Corrections replace the complete input at a higher revision with a non-decreasing recording time. Transactional validation leaves prior records readable. Same-revision conflicts and stale publications fail. Read older versions using `evidence.store.latest(path, workspace, source, revision=N)`. A checksum detects accidental corruption. It cannot authenticate the source or prevent a local writer changing the database.

Files remain on disk until the operator removes them. Use owner-only storage and encrypted backups. Before an upgrade, stop all writers and back up the entire private directory consistently. To roll back, use the previous revision with its matching copy. To purge, stop readers and writers, remove only the intended source files, exports, database and associated SQLite sidecars, then handle backups according to local policy. The optional evidence store is separate from dashboard state.

## Example validation report

Running the workflow template through the reader yields the following source totals. These describe coverage and matching only.

```json
{
  "rows": 1,
  "revision": 1,
  "currency": "USD",
  "totals": {
    "amount": "0.48",
    "unallocated": "0",
    "assigned": "0.48",
    "statement_delta": "0"
  },
  "coverage": {
    "days": 1,
    "represented": 1
  }
}
```
