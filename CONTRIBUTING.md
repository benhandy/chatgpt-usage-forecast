# Engineering guide

Start with a fictional decision. Run `python3 -m opportunities` to inspect the ranked output or `python3 dashboard.py --demo` and open [Home](http://127.0.0.1:8765/home) and try the [example](http://127.0.0.1:8765/demo). A supported version of Python 3.10 or later is the only runtime requirement. Keep local state outside version control.

## Follow one decision

| Boundary | Implementation | Invariant |
|---|---|---|
| Input | [Reader](evidence/ingest.py), [projections](evidence/providers.py), [snapshot store](evidence/store.py) | Allowlisted metadata only. Charges in exact trillionths, one currency per snapshot. Allocation conserves charges. |
| Economics | [Opportunity service](opportunities/service.py), [repricer](opportunities/engine.py) | Compare complete independent USD contracts in millionths. Reuse [contract settlement](lab/contracts.py) and [quality gates](decisions/quality.py). Do not combine those units with the lab's cents. |
| Workflow recommendation | [Exact search](opportunities/advice.py), [review](opportunities/recommendation.py) | Scope one record, price each allowed level, recheck goal and limits at review. [Worked example](docs/rollout-advice.md). |
| Selection | [Exact planner](opportunities/portfolio.py), [decision requests](opportunities/decision.py) | One action per workflow. Recompute on the server from a validated book. Preserve the pricing version and actual constraints. [Solver contract](docs/portfolio.md). |
| Operator | [Loopback HTTP](dashboard.py), [inbox](web/inbox/app.js) | The server derives the policy. The page identifies a row and a snapshot. Shared-key totals cannot grant control over a person. |
| Portfolio | [Atomic changes](shadow/portfolio.py), [historical reader](shadow/archived.py), [comparison](evidence/follow.py) | No silent action substitution. Approval binds all members. A later bill can be checked independently of current authorization. |
| Approval | [Registry](shadow/registry.py), [gateway](shadow/gateway.py) | Version conflicts fail closed. No network enforcement. Immutable receipts record the original simulated evidence digest and replay. |
| Follow-up | [Review](evidence/review.py), [original operations](operations.py) | Keep local disposition, comparable next-period drift and invoice evidence separate. A review cannot prove savings. |
| Research | [Protocol](docs/risk.md), [study](risk/study.py), [independent checker](scripts/check_study.py) | All decisions see only data available at cutoff. Record failures alongside improvements. |

The April forecast, June planner and annual lab retain separate settlement units, fixtures and clocks. The inbox is a different fictional workspace. Never join companies or dates across examples. For the long-form guides see [operations](docs/operations.md), [decisions](docs/decisions.md) and [stress testing](docs/stress.md).

## Trust boundary

Use a trusted single-user machine. Do not expose the loopback server through a proxy, tunnel or shared desktop. Host, fetch metadata and origin checks limit browser requests. Local processes and other users with access to this machine are outside that protection. There is no login, tenant isolation, authenticated approver or tamper-proof log. Hiding pseudonyms is a display choice. Actor aliases remain sensitive. Imported finance briefs omit private labels and use export-local record numbers. Treat dollar amounts and approval receipts as sensitive.

Use owner-only file permissions, an encrypted disk and approved aliases. A digest detects accidental changes. It cannot authenticate an input, validate workload mappings or prove that the supplied evaluations are representative. Review exports before sharing. Stop the server to clear the in-process snapshot cache. Back up the entire private directory before upgrades. Restore a matching database and source revision together. See [data deletion and retention](docs/evidence.md) and [rule expiry](docs/shadow.md).

[Browser uploads](opportunities/upload.py) use an in-memory token. The UI keeps it out of URLs, persistent web storage, receipts and navigation. Each of preflight, opening and active stages retains at most three inputs, up to 16 MB each. Previews cannot evict active sessions. Active sessions rotate on successful opens. Entry lifetime is one hour from preflight. Expiry is checked on use. Page reload drops the browser reference. Stop the process to release caches. Never treat an upload as a security boundary against other local processes. Browser selection starts no new scheduled job.

Large actor-free list responses for command-line sources use gzip when accepted. The cached compressed copy must reference the same validated row list. An invalid replacement must fail before the cache is considered. See [HTTP regression cases](tests/test_dashboard.py).

Direct `--opportunities` imports read a selected file, including older snapshots chosen by the operator. Use the evidence CLI with `--database` to check monotonic revisions before replacing a file. A gap in coverage, a partial period, a disputed statement, a shared account or unavailable terms can limit analysis. Do not fix a rejected input by inventing a contract or moving a date forward.

Never put real prompts, logs, customers, user IDs, secrets, absolute private paths, database files or raw provider responses in issues, screenshots or patches. For a security concern use a private maintainer contact or GitHub private vulnerability reporting if enabled. Share only a minimal synthetic reproduction.

## Reproduce the release checks

Run `python3 -m unittest discover -s tests` during development. The browser suite needs Node, Playwright, Chromium, axe-core and pypdf. Use a disposable environment. The [workflow](.github/workflows/offline.yml) pins CI versions, installation steps and the PDF package hash. Installation needs network access. The tests use local fixtures.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install pypdf==6.21.4
npm install --ignore-scripts --no-audit --no-fund --no-save --package-lock=false playwright@1.62.1 axe-core@4.14.1
./node_modules/.bin/playwright install --only-shell chromium
bash scripts/verify.sh
```

Linux may need Chromium system libraries as described in CI. Set `DEMO_PORT` to use a free loopback port or `SHOTS` to retain screenshots and PDFs. The script checks **committed HEAD** in a temporary archive. It compares golden CLI outputs, independently prices the historical and fresh paths, runs 12,000 plan checks and runs the browser suites listed in the script. Browser checks cover 320–1920 px, reduced motion, keyboard interactions, selected accessibility rules and PDF extraction. Automated checks cannot establish complete accessibility.

For a separate local performance run on macOS or Linux use `PYTHONPATH="$PWD" python3 scripts/benchmark.py`. On an eight-logical-CPU arm64 Mac with Python 3.13.2 the 25,000-row fixture took 1072.997 ms for a cold validated import. Median preview time was 5.678 ms with validated snapshot reuse and 953.598 ms with reuse disabled. Peak resident memory reached 190.3 MiB. These small-sample timings exclude network, concurrency and rendering. Serializing the whole list still took about 120 ms. The benchmark reports the raw samples, method and service file hashes.

### Review the decision as a user

Start with [design and accessibility](docs/clarity.md). Before submitting a UI change, run the demo without an existing database. Compare the same synthetic decision at phone and desktop widths. Verify the keyboard path, the exact financial figures in exports, and what survives a failed import. Keep screenshots free of names, account identifiers and private paths. Use `tests/period.cjs` for comparison scope and stale requests, `tests/drivers.cjs` for signed contributions and note privacy, `tests/statement.cjs` for playback, interruption, recovery and layout stability, `tests/rollout.cjs` for the keyboard, pointer, touch, print and no-request comparison checks, `tests/clarity.cjs` for the guided path, `tests/import_feedback.cjs` for import recovery and `tests/portfolio.cjs` for cross-screen arithmetic. Use `tests/outcomes.cjs` for invoice recovery, preview races, printing and redacted handoffs. [Generate the disposable next-invoice examples](docs/outcomes.md). Use the [browser benchmark](docs/performance.md) for comparison under load.

## Submit a change

1. Branch from current main. Reproduce the failure with fictional data. Keep an independent expected result for financial behavior.
2. Keep one behavior per commit where feasible. Explain any migration, rounding policy, compatibility limit or privacy implication. Preserve existing examples and published results.
3. Record the checks you ran and any remaining gaps. Include before and after captures for UI changes. A changed benchmark needs a new preregistered cohort and a documented version boundary.
4. Request independent review. Wait for required checks and resolve substantive findings before merging. Do not squash unrelated changes together.
