#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
test ! -e data
mkdir data

{
  date -u '+utc=%Y-%m-%dT%H:%M:%SZ'
  uname -a
  python3 --version
  if command -v timedatectl >/dev/null; then timedatectl show 2>&1 || true; fi
  if command -v chronyc >/dev/null; then chronyc tracking 2>&1 || true; fi
} > data/server-clock-context.txt

python3 ./common/clock_probe_server.py \
  --host 0.0.0.0 \
  --port 46060 \
  --requests 25 \
  --output ./data/server-probes.jsonl

printf '%s\n' 'RDINP CROSS-HOST CLOCK CALIBRATION SERVER: COMPLETE' > data/SERVER-COMPLETE
echo 'RDINP CROSS-HOST CLOCK CALIBRATION SERVER: COMPLETE'

