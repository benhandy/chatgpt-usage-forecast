#!/usr/bin/env bash
# Test committed sources only. Run from the repository root with the tools pinned
# in .github/workflows/offline.yml. No operator database is read or written.
set -euo pipefail
git rev-parse --verify HEAD
export DEMO_PORT="${DEMO_PORT:-8765}"
export PDF_PYTHON="${PDF_PYTHON:-$(command -v python3)}"
export NODE_PATH="${NODE_PATH:-$PWD/node_modules}"
export AXE="${AXE:-$(node -p "require.resolve('axe-core/axe.min.js')")}"
test -s "$AXE"
"$PDF_PYTHON" -c 'import pypdf'
node -e "require('playwright')"
work="$(mktemp -d)"
pid=
cleanup() {
  if [[ -n "$pid" ]]; then
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
  fi
  rm -r -- "$work"
}
trap cleanup EXIT
mkdir "$work/release"
git archive HEAD | tar -xf - -C "$work/release"
mkdir -p "${SHOTS:-$work/shots}"
shots="$(cd "${SHOTS:-$work/shots}" && pwd)"
cd "$work/release"

python3 -m unittest discover -s tests
python3 -B benchmark/check_score.py
python3 -B benchmark/run.py --split all --smoke --strict
python3 -B benchmark/reseal/run_reseal.py --smoke --strict
node tests/trail.cjs
python3 forecast.py --demo > "$work/forecast.md"
diff -u examples/forecast.md "$work/forecast.md"
python3 backtest.py --csv examples/backtest-daily-credits.csv --plan examples/plan.json > "$work/backtest.md"
diff -u examples/backtest.md "$work/backtest.md"
python3 stress.py full
python3 verify_stress.py
python3 risk_study.py --verify
python3 scripts/check_study.py
python3 scripts/check_settlement.py

# Confirm our own server bound the loopback port before sending any requests.
python3 dashboard.py --demo --port "$DEMO_PORT" > "$work/demo.log" &
pid=$!
for ((i=0; i<100; i++)); do
  kill -0 "$pid"
  if grep -Fq "Open http://127.0.0.1:$DEMO_PORT/home" "$work/demo.log"; then break; fi
  sleep 0.1
done
grep -F "Open http://127.0.0.1:$DEMO_PORT/home" "$work/demo.log"
for suite in arrival workspace period drivers vitrine browser decisions stress inbox portfolio import_feedback clarity rollout statement workflow recommendation outcomes onboarding statement_ui reconciliation connected; do
  echo "Running tests/$suite.cjs"
  mkdir -p "$shots/$suite"
  SHOTS="$shots/$suite" node "tests/$suite.cjs"
done
echo 'Offline checks passed.'
