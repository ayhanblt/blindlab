#!/usr/bin/env bash
# Bütün testler. Birbirinden bağımsız dört grubu aynı anda çalıştırır.
set -uo pipefail
cd "$(dirname "$0")/.."
run() { .venv/bin/python -m pytest -q -p no:cacheprovider "$@" 2>&1; }
run -m "not docker" & jobs=($!)
run -m docker --ignore tests/test_interruption.py --ignore tests/test_access.py & jobs+=($!)
run tests/test_access.py & jobs+=($!)
run tests/test_interruption.py & jobs+=($!)
failed=0
for job in "${jobs[@]}"; do wait "$job" || failed=1; done
exit "$failed"
