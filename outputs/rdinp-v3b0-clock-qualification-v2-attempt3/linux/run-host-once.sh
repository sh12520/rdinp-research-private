#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
export PYTHONDONTWRITEBYTECODE=1

ATTEMPT_ORDINAL=${1:-}
case "$ATTEMPT_ORDINAL" in
  1|2|3) ;;
  *) echo 'usage: run-host-once.sh <attempt-ordinal:1|2|3>' >&2; exit 2 ;;
esac
test "$(id -u)" -ne 0 || {
  echo 'run this wrapper as the ordinary user after sudo -v; do not use sudo bash' >&2
  exit 3
}
test ! -e data
sudo -n true
command -v tcpdump >/dev/null
tcpdump --help 2>&1 | grep -q -- '--immediate-mode'

MANIFEST_GATE=$(python3 ./verify_manifest.py .)
MANIFEST_SHA=$(sha256sum ./study-manifest.json | awk '{print $1}')
PLAN_SHA=$(python3 -c 'import json; print(json.load(open("qualification-plan.json"))["planSha256"])')

python3 - <<'PY'
import socket
sockets = []
try:
    for host, port in (("0.0.0.0", 46071), ("127.0.0.1", 46072)):
        current = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        current.bind((host, port))
        sockets.append(current)
finally:
    for current in sockets:
        current.close()
print("V3-B0 UDP PORT GATE: PASS 46071,46072")
PY

mkdir -p data/capture
printf '%s\n' "$MANIFEST_GATE" > data/package-manifest-gate.json
{
  echo 'osFamily=Linux'
  printf 'attemptOrdinal=%s\n' "$ATTEMPT_ORDINAL"
  printf 'packageManifestSha256=%s\n' "$MANIFEST_SHA"
  printf 'qualificationPlanSha256=%s\n' "$PLAN_SHA"
  if test -r /etc/machine-id; then
    printf 'machineIdSha256='; sha256sum /etc/machine-id | awk '{print $1}'
  fi
  if test -r /proc/sys/kernel/random/boot_id; then
    printf 'bootId='; tr -d '\n' < /proc/sys/kernel/random/boot_id; echo
  fi
  date -u '+utc=%Y-%m-%dT%H:%M:%SZ'
  uname -a
  python3 --version
  tcpdump --version 2>&1 | head -3
  if command -v chronyc >/dev/null; then chronyc tracking 2>&1 || true; fi
  if command -v timedatectl >/dev/null; then timedatectl status 2>&1 || true; fi
} > data/host-context.txt

CAPTURE_PID=''
SERVER_PID=''
RELAY_PID=''
stop_capture() {
  set +e
  if test -n "$CAPTURE_PID" && sudo -n kill -0 "$CAPTURE_PID" 2>/dev/null; then
    sudo -n kill -INT "$CAPTURE_PID" 2>/dev/null
    wait "$CAPTURE_PID" 2>/dev/null
  fi
  CAPTURE_PID=''
  set -e
}
cleanup_processes() {
  set +e
  if test -n "$RELAY_PID" && kill -0 "$RELAY_PID" 2>/dev/null; then kill "$RELAY_PID" 2>/dev/null; fi
  if test -n "$SERVER_PID" && kill -0 "$SERVER_PID" 2>/dev/null; then kill "$SERVER_PID" 2>/dev/null; fi
  if test -n "$RELAY_PID"; then wait "$RELAY_PID" 2>/dev/null; fi
  if test -n "$SERVER_PID"; then wait "$SERVER_PID" 2>/dev/null; fi
  set -e
  stop_capture
}
trap cleanup_processes EXIT

sudo -n tcpdump --immediate-mode -i any -U -s 0 -nn -w - 'udp port 46071' \
  > data/capture/qualification.pcap 2> data/capture/tcpdump.log &
CAPTURE_PID=$!
for _ in $(seq 1 200); do
  if test -s data/capture/qualification.pcap && \
     test "$(stat -c '%s' data/capture/qualification.pcap)" -ge 24; then break; fi
  sudo -n kill -0 "$CAPTURE_PID" 2>/dev/null || {
    echo 'tcpdump exited before capture readiness' >&2
    exit 20
  }
  sleep 0.02
done
test "$(stat -c '%s' data/capture/qualification.pcap)" -ge 24 || {
  echo 'tcpdump capture readiness deadline exceeded' >&2
  exit 21
}

python3 ./common/clock_server.py \
  --host 127.0.0.1 --port 46072 \
  --plan ./qualification-plan.json \
  --ready-timeout-ms 600000 --session-timeout-ms 120000 \
  --final-linger-ms 3500 \
  --output-dir ./data/server --ready-file ./data/server.ready \
  > ./data/server-process.log 2>&1 &
SERVER_PID=$!
for _ in $(seq 1 6000); do
  test -f ./data/server.ready && break
  kill -0 "$SERVER_PID" 2>/dev/null || {
    echo 'V3-B0 server exited before readiness' >&2
    exit 31
  }
  sleep 0.1
done
test -f ./data/server.ready || { echo 'V3-B0 server readiness deadline exceeded' >&2; exit 32; }

python3 ./common/loss_relay.py \
  --listen-host 0.0.0.0 --listen-port 46071 \
  --server-host 127.0.0.1 --server-port 46072 \
  --plan ./qualification-plan.json \
  --ready-timeout-ms 600000 --session-timeout-ms 120000 \
  --final-linger-ms 4000 \
  --output-dir ./data/relay --ready-file ./data/relay.ready \
  > ./data/relay-process.log 2>&1 &
RELAY_PID=$!
for _ in $(seq 1 6000); do
  test -f ./data/relay.ready && break
  kill -0 "$RELAY_PID" 2>/dev/null || {
    echo 'V3-B0 relay exited before readiness' >&2
    exit 33
  }
  sleep 0.1
done
test -f ./data/relay.ready || { echo 'V3-B0 relay readiness deadline exceeded' >&2; exit 34; }

echo 'RDINP V3-B0 CLOCK QUALIFICATION HOST: READY UDP 46071'

SERVER_EXIT=''
RELAY_EXIT=''
while test -z "$SERVER_EXIT" || test -z "$RELAY_EXIT"; do
  if test -z "$SERVER_EXIT" && ! kill -0 "$SERVER_PID" 2>/dev/null; then
    set +e; wait "$SERVER_PID"; SERVER_EXIT=$?; set -e; SERVER_PID=''
  fi
  if test -z "$RELAY_EXIT" && ! kill -0 "$RELAY_PID" 2>/dev/null; then
    set +e; wait "$RELAY_PID"; RELAY_EXIT=$?; set -e; RELAY_PID=''
  fi
  if test -z "$SERVER_EXIT" || test -z "$RELAY_EXIT"; then sleep 0.1; fi
done

# Bounded capture drain: require three stable positive-size observations.
stable=0
previous=-1
for _ in $(seq 1 150); do
  current=$(stat -c '%s' data/capture/qualification.pcap)
  if test "$current" -gt 24 && test "$current" -eq "$previous"; then
    stable=$((stable + 1))
  else
    stable=0
  fi
  test "$stable" -ge 3 && break
  previous=$current
  sleep 0.02
done
test "$stable" -ge 3 || { echo 'capture drain deadline exceeded' >&2; exit 41; }
stop_capture

printf 'serverExitCode=%s\nrelayExitCode=%s\npackageManifestSha256=%s\nqualificationPlanSha256=%s\nattemptOrdinal=%s\n' \
  "$SERVER_EXIT" "$RELAY_EXIT" "$MANIFEST_SHA" "$PLAN_SHA" "$ATTEMPT_ORDINAL" \
  > data/host-run.meta

python3 - "$SERVER_EXIT" "$RELAY_EXIT" <<'PY'
from __future__ import print_function
import json
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path("common").resolve()))
from pcap_evidence import parse_pcap, parse_tcpdump_log

server_exit = int(sys.argv[1])
relay_exit = int(sys.argv[2])
server = json.loads(pathlib.Path("data/server/server-summary.json").read_text(encoding="utf-8"))
relay = json.loads(pathlib.Path("data/relay/relay-summary.json").read_text(encoding="utf-8"))
errors = []
records = parse_pcap(pathlib.Path("data/capture/qualification.pcap"), errors, 46071)
counters = parse_tcpdump_log(pathlib.Path("data/capture/tcpdump.log"), errors)
if counters["captured"] != len(records): errors.append("pcap-vs-captured")
if counters["received"] != counters["captured"]: errors.append("capture-received-minus-captured")
if counters["dropped"] != 0: errors.append("capture-kernel-drops")
if not records: errors.append("capture-empty")
if server_exit != 0 or relay_exit != 0 or not server.get("valid") or not relay.get("valid"):
    errors.append("host-runtime-invalid")
summary = {
    "capturedPcapRecords": len(records), "tcpdump": counters,
    "externalUdpPort": 46071, "errors": errors, "valid": not errors,
}
pathlib.Path("data/capture/capture-summary.json").write_text(
    json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps(summary, sort_keys=True))
if errors: raise SystemExit(1)
PY

printf '%s\n' 'RDINP V3-B0 CLOCK QUALIFICATION HOST: COMPLETE' > data/HOST-SUCCESS
trap - EXIT
echo 'RDINP V3-B0 CLOCK QUALIFICATION HOST: COMPLETE'
