#!/usr/bin/env bash
# Run locally from a trusted clone. Do not write generated documents to the checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
workdir="$(mktemp -d)"
printf 'Reports will be saved in %s\n' "$workdir"
mkdir "$workdir/base"
git archive 3ddcc945c8b244e660688edc05baa6eaa5859755 | tar -x -C "$workdir/base"
python3 -B benchmark/check_score.py
python3 -B benchmark/run.py --split all --compare "$workdir/base" --output "$workdir/regression.json" --strict
python3 -B benchmark/reseal/run_reseal.py --compare "$workdir/base" --output "$workdir/confirmation.json" --strict
