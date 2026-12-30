#!/usr/bin/env bash
# Bütün testler. Birbirinden bağımsız grupları aynı anda çalıştırır.
set -uo pipefail
cd "$(dirname "$0")/.."
run() { .venv/bin/python -m pytest -q -p no:cacheprovider "$@" 2>&1; }
slow=(test_access test_blindness test_golden test_interruption test_jev_run test_judging test_known_experiment test_parallel_docker test_retest test_reviews test_studio_run test_tester)  # her biri ayrı grup
ignored=("${slow[@]/#/--ignore=tests/}")
ignored=("${ignored[@]/%/.py}")
run -m "not docker" & jobs=($!)
run -m docker "${ignored[@]}" & jobs+=($!)
for name in "${slow[@]}"; do run "tests/$name.py" & jobs+=($!); done
failed=0
for job in "${jobs[@]}"; do wait "$job" || failed=1; done
exit "$failed"
