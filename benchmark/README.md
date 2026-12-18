# Offline export benchmark

Use Python 3.10+ and only the standard library, with a trusted checkout and the generated synthetic documents. Run from the application root. Commands below use a temporary directory outside the checkout.

```sh
workdir="$(mktemp -d)"
python3 benchmark/run.py --split all --output "$workdir/results.json"
```

This regenerates and checks all inputs and scores the current source and naive comparator. To replay all three engines offline, first materialize the baseline from a clone with the pinned commit available locally. An archive alone does not include Git history. A separate extracted copy of the baseline works too.

```sh
mkdir -p "$workdir/base"
git archive 3ddcc945c8b244e660688edc05baa6eaa5859755 | tar -xf - -C "$workdir/base"
python3 benchmark/run.py --split all --source . --compare "$workdir/base" --output "$workdir/paired.json"
```

Use these for a fast pull-request check, corpus-only audit and a single reproducible example.

```sh
python3 benchmark/run.py --split dev --smoke --strict
python3 benchmark/run.py --split all --verify
python3 benchmark/run.py --split dev --case dev-00-00 --export "$workdir/example" --output "$workdir/one.json"
```

The smoke selection uses one fixed scenario per design. Strict mode fails on candidate safety issues or adapter exceptions. It does not enforce coverage targets. Choose dev, eval, final or all. Repeat the case option to select several bundles. Export writes raw fictional files and the expected ledger with source coordinates and SHA-256 for each document. Keep generated files out of Git. Raw files include privacy probes and intentionally damaged examples. Do not open them in desktop applications. The scoring harness is for its own generated documents and trusted application code, with no network calls or persistent customer state.

## What to inspect

* [Protocol](protocol.md), [financial rules](finance.md) and [layout inventory](layouts.md) define the scope. Design 48 in [annex.py](annex.py) places a vertical cover between two cost-center sheets, each with signed project entries.
* [Commitment](commitment.json) records the initial protocol, seed digest, available files and baseline. [Freeze](freeze.json) records the completed harness, normalized checks and semantic partition hashes. Hashes establish reproducibility, without proving custody or blinding. The seed is in ledger.py. All published examples are now regression tests.
* SHA-256 covers canonical compact, sorted-key JSON in ASCII. The partition digest uses ordered case hashes including facts without the probe, source maps, metadata, structural digest and ordered pairs of names and document SHA-256. Layout checks compare transport, sorted base field roles and structural conventions. Projected roles can recur even when combinations differ. This cannot exclude conceptual similarity or every near-duplicate. Identifiers, fictional organizations, ordered document hashes and sorted monetary vectors are also checked across splits. Source digests cover Python files recursively except hidden paths, benchmark, node_modules and bytecode caches.
* Each case in the JSON includes expected facts and source coordinates, input hashes, outcomes and preview calls. Marker strings are redacted after scoring. The naive comparator asserts first-row header sums with no period inference, checks or recovery. It can identify some amounts but cannot earn complete-answer credit when a period is required. Damaged formats it cannot read count as comparator exceptions. The application receives the same document bytes through a dedicated interpreter. Filenames are used solely for comparator transport decoding. No benchmark fact is sent to the importer.
* Scorecard fields use numerator and denominator pairs. A zero denominator means undefined. Overall and grouped paired wins and losses compare combined answerable successes. Macro rates equally weight defined family rates. Impact on charges and on amounts due is separate. Comparable wrong amounts only count once per case. Unsupported settlements without a single comparable target stay in safety counts. A full paired file can be inspected by split, mix, design, family, format, scenario and disposition. Run each split separately for nested breakdowns. Aggregate results in a mixed run include development and must never be labeled blind. To compare releases, retain individual outputs and disclose any later changes.

The harness observes a structured preview. Verify visual emphasis, actual Undo, navigation, state loss, privacy beyond the probe and downstream claims separately in the browser. The protocol is synthetic and does not estimate customer success.
