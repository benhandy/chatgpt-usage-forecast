# Local owner review

Each workspace, source, currency workflow and stable row ID gets one current investigation. A single local operator can start, resolve and reopen the review. Resolution records a local disposition only. It cannot verify an owner, send an alert, approve a rule or establish realized savings. Preview text stays on this machine. Keep the private database and backups restricted.

## Reading the signals

- Retry load is flagged when extra attempts reach at least 5% of requests. This is a threshold on this window. Without a prior comparable count, no trend is inferred.
- An increase of at least 10% over the volume-adjusted reference is flagged when the increase is positive. A positive amount against a zero reference receives a separate warning. The reference uses the current number of calls at prior per-call units and prior price. Compare the remaining variance with model mix, price and contract effects before attributing a cause.
- A missing or unmatched statement, unassigned owner, blocked change or supported opportunity creates a review item. Decision gates supply reasons including stale records and critical quality failures. Repeated signals appear once. Review is due three calendar days after the evidence recording date. The initial date remains fixed while a finding is under review.
- A change in the finding leads to a fresh review. Existing history is retained as numbered local events. Each action checks the evidence fingerprint and prior review sequence inside one transaction. A conflicting or repeated submission must refresh first.

## Financial interpretation

All amounts use millionths of the displayed currency. The recorded amount comes from operator-supplied service evidence. Statement matching is a separate check across that evidence source. The modeled plan uses repriced service cost plus the setup fee. Quality delta compares paired candidate and baseline pass rates in basis points. Missing metrics are unavailable.

Starting review stores the current plan as an expectation for the immediately following window. A later snapshot can show the earlier plan and signed drift, recorded charge less plan, only when the source, currency, scope, row ID, owner, request count and distinct outcomes match and the periods touch. A later review start for that same end date updates the comparison reference. Original review event amounts remain in the local history. Changes to terms, operating quality, activation and invoicing may all contribute to drift. The app has no evidence of provider execution. Use [invoice reconciliation](operations.md) for separate billing review.
