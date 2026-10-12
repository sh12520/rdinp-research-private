#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
export PYTHONDONTWRITEBYTECODE=1

python3 --version
python3 ./verify_manifest.py .
python3 -m unittest discover -v -s tests -p 'test*.py'
python3 ./tests/compile_sources.py
bash -n ./linux/run-host-matrix-once.sh
bash -n ./linux/package-host-evidence-once.sh
test ! -e data
test ! -e rdinp-clock-v3a2-host-evidence.tar.gz
test ! -e rdinp-clock-v3a2-host-evidence.tar.gz.sha256
echo 'RDINP V3-A2 CROSS-HOST RETRY SERVER PREFLIGHT: PASS'
echo 'Formal run must still verify UDP ports 46061 and 46062 are available.'
