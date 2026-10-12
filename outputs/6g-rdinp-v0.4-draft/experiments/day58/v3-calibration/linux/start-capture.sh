#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 || $# -ne 2 ]]; then
  echo "usage as root: $0 output_directory trial_id" >&2
  exit 2
fi
OUTPUT_DIR=$1
TRIAL_ID=$2
[[ ${TRIAL_ID} =~ ^[A-Za-z0-9._-]{1,64}$ ]] || { echo "invalid trial id" >&2; exit 2; }
mkdir -p -- "${OUTPUT_DIR}"
PID_FILE="${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.pid"
[[ ! -e ${PID_FILE} ]] || { echo "capture pid file exists" >&2; exit 3; }

ip netns exec rdinp32-r tcpdump --immediate-mode -i any -U -n -s 0 -w "${OUTPUT_DIR}/${TRIAL_ID}.pcap" 'udp port 49010' >"${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.log" 2>&1 &
PID=$!
echo "${PID}" >"${PID_FILE}"
READY=0
for _ in $(seq 1 250); do
  if ! kill -0 "${PID}" 2>/dev/null; then
    cat "${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.log" >&2 || true
    rm -f -- "${PID_FILE}"
    exit 4
  fi
  if grep -q 'listening on' "${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.log"; then READY=1; break; fi
  sleep 0.02
done
[[ ${READY} -eq 1 ]] || { echo "tcpdump readiness deadline exceeded" >&2; exit 5; }
echo "capture started for ${TRIAL_ID}"
