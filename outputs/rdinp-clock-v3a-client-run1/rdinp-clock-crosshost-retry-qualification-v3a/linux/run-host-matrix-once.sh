#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
export PYTHONDONTWRITEBYTECODE=1
test ! -e data

MANIFEST_GATE=$(python3 ./verify_manifest.py .)
MANIFEST_SHA=$(sha256sum ./study-manifest.json | awk '{print $1}')
python3 - <<'PY'
import socket
sockets = []
try:
    for host, port in (("0.0.0.0", 46061), ("127.0.0.1", 46062)):
        current = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        current.bind((host, port))
        sockets.append(current)
finally:
    for current in sockets:
        current.close()
print("V3-A UDP PORT GATE: PASS 46061,46062")
PY
mkdir data
printf '%s\n' "$MANIFEST_GATE" > data/package-manifest-gate.json

{
  echo 'osFamily=Linux'
  if test -r /etc/machine-id; then
    printf 'machineIdSha256='
    sha256sum /etc/machine-id | awk '{print $1}'
  elif test -r /proc/sys/kernel/random/boot_id; then
    printf 'machineIdSha256='
    sha256sum /proc/sys/kernel/random/boot_id | awk '{print $1}'
  else
    echo 'machineIdSha256=UNAVAILABLE'
  fi
  date -u '+utc=%Y-%m-%dT%H:%M:%SZ'
  uname -a
  python3 --version
  if test -r /proc/sys/kernel/random/boot_id; then
    printf 'bootId='
    cat /proc/sys/kernel/random/boot_id
  fi
  if command -v chronyc >/dev/null; then chronyc tracking 2>&1 || true; fi
  if command -v timedatectl >/dev/null; then timedatectl status 2>&1 || true; fi
} > data/host-context.txt

SERVER_PID=''
RELAY_PID=''
cleanup_processes() {
  set +e
  if test -n "$RELAY_PID" && kill -0 "$RELAY_PID" 2>/dev/null; then kill "$RELAY_PID" 2>/dev/null; fi
  if test -n "$SERVER_PID" && kill -0 "$SERVER_PID" 2>/dev/null; then kill "$SERVER_PID" 2>/dev/null; fi
  if test -n "$RELAY_PID"; then wait "$RELAY_PID" 2>/dev/null; fi
  if test -n "$SERVER_PID"; then wait "$SERVER_PID" 2>/dev/null; fi
  set -e
}
trap cleanup_processes EXIT

python3 ./common/qualification_server.py \
  --host 127.0.0.1 \
  --port 46062 \
  --plan ./qualification-plan.json \
  --ready-timeout-ms 600000 \
  --session-timeout-ms 180000 \
  --final-linger-ms 3500 \
  --output-dir ./data/server \
  --ready-file ./data/server.ready \
  > ./data/server-process.log 2>&1 &
SERVER_PID=$!

for _ in $(seq 1 6000); do
  test -f ./data/server.ready && break
  kill -0 "$SERVER_PID" 2>/dev/null || {
    echo 'V3-A server exited before readiness' >&2
    exit 31
  }
  sleep 0.1
done
test -f ./data/server.ready || {
  echo 'V3-A server readiness deadline exceeded' >&2
  exit 32
}

python3 ./common/loss_relay.py \
  --listen-host 0.0.0.0 \
  --listen-port 46061 \
  --server-host 127.0.0.1 \
  --server-port 46062 \
  --plan ./qualification-plan.json \
  --ready-timeout-ms 600000 \
  --session-timeout-ms 180000 \
  --final-linger-ms 4000 \
  --output-dir ./data/relay \
  --ready-file ./data/relay.ready \
  > ./data/relay-process.log 2>&1 &
RELAY_PID=$!

for _ in $(seq 1 6000); do
  test -f ./data/relay.ready && break
  kill -0 "$RELAY_PID" 2>/dev/null || {
    echo 'V3-A relay exited before readiness' >&2
    exit 33
  }
  sleep 0.1
done
test -f ./data/relay.ready || {
  echo 'V3-A relay readiness deadline exceeded' >&2
  exit 34
}

echo 'RDINP V3-A CROSS-HOST RETRY HOST: READY UDP 46061'

SERVER_EXIT=''
RELAY_EXIT=''
while test -z "$SERVER_EXIT" || test -z "$RELAY_EXIT"; do
  if test -z "$SERVER_EXIT" && ! kill -0 "$SERVER_PID" 2>/dev/null; then
    set +e; wait "$SERVER_PID"; SERVER_EXIT=$?; set -e
    SERVER_PID=''
    if test "$SERVER_EXIT" -ne 0 && test -n "$RELAY_PID"; then kill "$RELAY_PID" 2>/dev/null || true; fi
  fi
  if test -z "$RELAY_EXIT" && ! kill -0 "$RELAY_PID" 2>/dev/null; then
    set +e; wait "$RELAY_PID"; RELAY_EXIT=$?; set -e
    RELAY_PID=''
    if test "$RELAY_EXIT" -ne 0 && test -n "$SERVER_PID"; then kill "$SERVER_PID" 2>/dev/null || true; fi
  fi
  if test -z "$SERVER_EXIT" || test -z "$RELAY_EXIT"; then sleep 0.1; fi
done

printf 'serverExitCode=%s\nrelayExitCode=%s\npackageManifestSha256=%s\n' \
  "$SERVER_EXIT" "$RELAY_EXIT" "$MANIFEST_SHA" > data/host-run.meta
PYTHONDONTWRITEBYTECODE=1 python3 - "$SERVER_EXIT" "$RELAY_EXIT" <<'PY'
from __future__ import print_function
import json
import pathlib
import sys

server_exit = int(sys.argv[1])
relay_exit = int(sys.argv[2])
server_path = pathlib.Path("data/server/server-summary.json")
relay_path = pathlib.Path("data/relay/relay-summary.json")
if not server_path.is_file() or not relay_path.is_file():
    raise SystemExit("missing host summaries")
server = json.loads(server_path.read_text(encoding="utf-8"))
relay = json.loads(relay_path.read_text(encoding="utf-8"))
if server_exit != 0 or relay_exit != 0 or not server.get("valid") or not relay.get("valid"):
    raise SystemExit("host runtime invalid: server=%d relay=%d" % (server_exit, relay_exit))
PY

printf '%s\n' 'RDINP V3-A CROSS-HOST RETRY HOST: COMPLETE' > data/HOST-SUCCESS
trap - EXIT
echo 'RDINP V3-A CROSS-HOST RETRY HOST: COMPLETE'
