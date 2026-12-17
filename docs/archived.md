# Check a historical decision against a later bill

A later invoice may arrive after the original recommendation has aged out. Keep the exact, de-identified baseline and its private approval database. Reloading an older source cannot authorize a fresh change based on stale data. A saved approval can still supply its original modeled costs for comparison.

## Which approval qualifies?

The [archive reader](../shadow/archived.py) uses the validated source in the current session. It opens an existing database for reading. It looks for the most recent portfolio approval with the same workspace, source, currency, simulation mode and full snapshot fingerprint. The fingerprint includes normalized evidence, supplied contracts, revision and budget. Even a small input correction produces a different identity. A preview, individual rule, external JSON receipt or changed source cannot supply a matching portfolio approval.

The reader checks the stored schema, pricing version, receipt digests, selected rows, linked original rule records, replay counts, constraints and financial totals. A damaged matching record blocks retrieval. The reader never searches for a more favorable result. Changed application formats may require a separate copy of the original release and its matching private database. Digests detect accidental changes. Anyone able to edit the database has access to trusted local state.

## How to interpret the result

An approval is a record of a **local simulation**. An expired, paused, individually edited or rolled-back rule can have a valid historical approval. The comparison uses the original choices, setup fees and modeled bill, regardless of later rule state. Reading history does not restore an active rule, issue an approval token or grant operator permissions.

For example, the prior minimum-setup plan modeled $708 for Support triage and $560 for Invoice extraction. A later $1,200 triage bill is $492 above that plan when scope, volume, successful outcomes and service evidence are comparable. The report cannot establish whether any saving occurred. Volume-adjusted reference cost stays unavailable when the earlier view cannot supply eligible pricing terms. Do not replace a current validated source with a corrected date just to bypass a freshness guard.

Use `python3 -m unittest discover -s tests -p 'test_archived.py'` to exercise missing data, aged approvals, rollback, version selection and damaged records.
