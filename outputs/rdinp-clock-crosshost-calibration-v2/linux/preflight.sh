#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"

command -v python3 >/dev/null
python3 -c 'import sys; assert sys.version_info >= (3, 6)'
python3 ./verify_manifest.py .
python3 -m py_compile \
  ./common/clock_bound.py \
  ./common/retry_budget.py \
  ./common/clock_probe_server.py \
  ./common/clock_probe_client.py \
  ./analyze_calibration.py
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s ./tests -p 'test_*.py' -v
bash -n ./linux/preflight.sh ./linux/run-server-once.sh
test ! -e data

echo "python=$(python3 --version 2>&1)"
echo "RDINP CROSS-HOST BOUNDED-RETRY CLOCK CALIBRATION V2 SERVER PREFLIGHT: PASS"
