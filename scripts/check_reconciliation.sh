#!/usr/bin/env bash
# Offline. Use a local Git checkout with the benchmark baseline in history.
set -eu
cd "$(dirname "$0")/.."
dest="${1:-$(mktemp -d)/results}"
test ! -e "$dest" || { echo "Choose a new report directory." >&2; exit 1; }
work="$(mktemp -d)"
trap 'rm -r -- "$work"' EXIT
mkdir "$work/base" "$work/candidate"
git archive 1409fce64fe707fe02706a67ee61464f76cb8bf3 | tar -xf - -C "$work/base"
git archive HEAD | tar -xf - -C "$work/candidate"
python3 -B "$work/candidate/benchmark/reconciliation/replay.py" \
  --baseline "$work/base" --candidate "$work/candidate" --out "$dest"
for study in "$dest"/study*; do head -n 21 "$study/scorecard.md"; done
echo "Full offline results in $dest"
