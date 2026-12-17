# Shadow rules

A shadow rule evaluates a proposed change locally. **Active** means available to the offline simulator. No request leaves your machine and no provider setting, production workload or invoice changes. A shadow result is an estimate. It is never proof of realized savings.

## Approval trail

1. **Preview impact.** The server revalidates the workflow and computes an eligible offer. A preview is valid for 15 minutes, tied to the exact pricing, input evidence, scope and current rule version. The proposed rule expires seven days from preview. The caller supplies a trusted snapshot. Never let a browser submit its own policy, prices or eligibility flags.
2. **Approve shadow rule.** The server recomputes the offer. SQLite serializes the version comparison, token consumption, replay and receipt. A matching double click returns the existing result. Another preview for the old version becomes invalid. The local receipt records the reference and candidate models, owner label, evidence digest, service prices, setup fee, replay and expiry. A digest helps detect accidental changes. It cannot authenticate a reviewer or defend against modification by someone with database access.

The approval replay evaluates disjoint traffic cohorts, so volume does not require storing individual events. For the 10,000-call example, 2,000 protected calls bypass changes, 8,000 would route, and 400 extra fallback calls produce 10,400 attempts. The service estimate comes from the contract calculator. The simulation subtracts that estimate and the one-time fee from baseline service cost. It assumes the supplied outcome and fallback evidence holds. No artificial event ordering or budget-limit savings are inferred from aggregates.

Pause before replacing an active rule. Rollback restores the prior non-expired rule if its evidence still matches, otherwise it clears the rule. Rolling back the first approval also clears it. Pause and rollback require the current version. Each transition advances the version, even when it restores an older receipt. The last 50 transitions appear in the history view. Prior receipts remain in the local SQLite file. Expiry is checked on use. A changed evidence digest makes the existing rule stale. No scheduled process runs.

## Offline gateway example

Run from the repository root. The snippet uses a temporary local database and only fictional metadata. A one-dollar cap is attached for an independent, ordered test. The cap applies to that exact scope in this mock gateway.

```sh
python3 - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from shadow import preview, approve, change
from shadow.gateway import reserve, finish

with TemporaryDirectory() as tmp:
    path = Path(tmp) / 'sandbox.db'
    scope, evidence = 'demo/support/triage/atlas', 'synthetic-snapshot-1'
    spec = dict(scope=scope, evidence=evidence, owner='Support',
                action='route', model='Atlas', candidate='Swift', budget=1_000_000,
                calls=10_000, protected=2_000, routable=8_000, fallbacks=400,
                before=1_200_000_000, after=608_000_000, fee=100_000_000)
    quote = preview(path, spec)
    approved = approve(path, spec, quote['token'])
    assert approved['receipt']['replay']['net'] == 492_000_000
    version = approved['version']
    event = dict(scope=scope, id='batch-1', amount=700_000, protected=False,
                 duplicate=False, routable=True)
    decision = reserve(path, scope, version, evidence, event)
    assert decision['decision'] == 'would-route'
    assert reserve(path, scope, version, evidence, event) == decision
    finish(path, scope, version, evidence, event['id'], actual=600_000)
    second = dict(event, id='batch-2', amount=500_000)
    assert reserve(path, scope, version, evidence, second)['decision'] == 'would-limit'
    assert change(path, scope, version, 'rollback', evidence)['status'] == 'none'
    print('Shadow test passed')
PY
```

### Gateway boundary

- All prices and reservations are integer micro-USD. One dollar is 1,000,000 micros. A reservation is an upper bound on the event's modeled service cost, including potential retries. The optional monthly budget covers event service cost only. Setup is accounted for separately in the offer.
- The trusted caller resolves the workspace, account, workflow and model into a stable scope. It must supply the **current** evidence digest, approved version, eligibility flags and a globally unique event ID within that scope. Real shared keys, native seat reports and arbitrary user labels cannot prove a workflow. Do not accept unknown traffic as eligible. The mock library is an in-process API, without HTTP, authentication or production enforcement.
- A mismatched scope, missing, paused, expired or superseded approval yields **unsupported**. For a matching rule, the priority is protected traffic → attested duplicates → hard budget → eligible route → warning → ordinary traffic. Protected calls **allow** and count against the budget even when above it. Duplicate removal returns **would-suppress**. A strict excess returns **would-limit**. Eligible routing returns **would-route**. Remaining calls at or above 80% of budget return **would-warn**, otherwise **allow**.
- Allow, route and warn hold the requested amount atomically for five minutes. Suppressed and limited events hold nothing. Finish once with the actual amount from zero through the reserved amount. Omit the amount to cancel. Identical retries reuse the original event. Reusing a key for changed inputs or settling differently is rejected. Use a new ID for a distinct attempt.
- Spending resets at UTC month boundaries. Settlement remains in the reservation's original month. Old IDs remain reserved for deduplication. New versions do not reset the month's spending. Prior-version holds stay budgeted until their five-minute lease expires and cannot settle after a version change. A late or stale call cannot change an active rule.
- Keep database files and exports private. Identifiers must already be pseudonymous. The field allowlist and credential-prefix checks cannot detect all sensitive identifiers. Do not use real account credentials or message content. The mock does not automatically purge receipts or event IDs. Stop the process and back up the relevant local database before a deliberate reset. Deleting its history also loses deduplication and spending state.

To verify concurrent reservations, duplicate clicks, stale previews, expired leases, protected work and rollback, run `python3 -m unittest discover -s tests -p 'test_shadow*.py'`.
