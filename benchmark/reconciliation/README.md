# Reproduce the invoice studies

From the repository root with the history of main available, run `bash scripts/check_reconciliation.sh`. Only Git, tar and Python 3.13 with its standard library are needed. The optional argument names a new output directory. Work is offline. The script extracts the committed trees, restores each study from its frozen inventory, tests the independent oracle and pairs the baseline with the current head. It checks the population, safety flags and loss of previous answers. Inspect the generated summary even when the command passes.

From an extracted source package use `python3 -B benchmark/reconciliation/replay.py --baseline /path/to/extracted-1409fce --candidate . --out /path/to/new-directory`. Keep unrelated files out of the source trees. Generated timing and source signatures vary with the environment and revision. Each new comparison is a regression replay.

- [Study one](study1/protocol.md) exposed incomplete statement recognition.
- [Study two](study2/protocol.md) exposed missed identity and period conflicts.
- [Study three](study3/protocol.md) tested the repaired version on another set of exports.
- [Engineering report](../../docs/reconciliation.md) records first attempts, subsequent results and limitations.
- [Example writer](example.py) produces the public workbook with `python3 -m benchmark.reconciliation.example`.

Identical files are stored once, in the earliest study that contains their hash. For example, the [accounting ledger](study1/ledger.py), [scorer](study1/score.py) and [oracle methodology](study1/methodology.md) are shared. The loader rebuilds the exact original directory from its manifest before executing the frozen runner. Treat frozen files as evidence. Evolve the benchmark by adding a study with its own independent protocol. Never overwrite an earlier observation.
