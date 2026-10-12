#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
export PYTHONDONTWRITEBYTECODE=1

python3 --version
python3 ./verify_manifest.py .
python3 -m unittest discover -v -s tests -p 'test*.py'
python3 ./tests/compile_sources.py
for script in ./linux/*.sh; do bash -n "$script"; done
command -v tcpdump >/dev/null
tcpdump --help 2>&1 | grep -q -- '--immediate-mode'
test ! -e data
test ! -e analysis
test ! -e trusted
test ! -e rdinp-v3b0-clock-host-evidence.tar.gz
test ! -e rdinp-v3b0-clock-host-evidence.tar.gz.sha256
echo 'RDINP V3-B0 CLOCK QUALIFICATION SERVER PREFLIGHT: PASS'
echo 'Formal host run requires: sudo -v, then run-host-once.sh as the ordinary user.'
echo 'V3-B composition remains blocked until a qualification report is generated.'
