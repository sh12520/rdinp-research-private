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

set +e
python3 ./common/clock_probe_server.py \
  --host 0.0.0.0 \
  --port 46061 \
  --expected-samples 25 \
  --burst-bound 2 \
  --ready-timeout-ms 600000 \
  --session-timeout-ms 75000 \
  --finish-linger-ms 3000 \
  --events-output ./data/server-events.jsonl \
  --summary-output ./data/server-summary.json
SERVER_EXIT=$?
set -e

printf 'serverExitCode=%s\n' "$SERVER_EXIT" > data/server-run.meta
if [ "$SERVER_EXIT" -eq 0 ]; then
  printf '%s\n' 'RDINP CROSS-HOST BOUNDED-RETRY CLOCK SERVER: COMPLETE' > data/SERVER-SUCCESS
  echo 'RDINP CROSS-HOST BOUNDED-RETRY CLOCK SERVER: COMPLETE'
else
  printf '%s\n' 'RDINP CROSS-HOST BOUNDED-RETRY CLOCK SERVER: FAILED' > data/SERVER-FAILED
  echo "RDINP CROSS-HOST BOUNDED-RETRY CLOCK SERVER: FAILED exit=${SERVER_EXIT}" >&2
fi
exit "$SERVER_EXIT"
