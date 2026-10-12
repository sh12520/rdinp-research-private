#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 || $# -ne 3 ]]; then
  echo "usage as root: $0 output_directory trial_id expected_packet_records" >&2
  exit 2
fi

OUTPUT_DIR=$1
TRIAL_ID=$2
EXPECTED_PACKETS=$3
[[ ${TRIAL_ID} =~ ^[A-Za-z0-9._-]{1,64}$ ]] || { echo "invalid trial_id" >&2; exit 2; }
[[ ${EXPECTED_PACKETS} =~ ^[1-9][0-9]*$ ]] || { echo "expected_packet_records must be positive" >&2; exit 2; }
mkdir -p -- "${OUTPUT_DIR}"
PID_FILE="${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.pid"
[[ ! -e ${PID_FILE} ]] || { echo "capture pid file already exists" >&2; exit 3; }

ip netns exec rdinp60-r tcpdump --immediate-mode -i any -U -n -s 0 \
  -c "${EXPECTED_PACKETS}" -w "${OUTPUT_DIR}/${TRIAL_ID}.pcap" \
  'udp port 49360' >"${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.log" 2>&1 &
CAPTURE_PID=$!
echo "${CAPTURE_PID}" >"${PID_FILE}"

CAPTURE_READY=0
for _ in $(seq 1 250); do
  if ! kill -0 "${CAPTURE_PID}" 2>/dev/null; then
    cat "${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.log" >&2 || true
    rm -f -- "${PID_FILE}"
    echo "tcpdump exited before readiness" >&2
    exit 4
  fi
  if grep -q 'listening on' "${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.log"; then
    CAPTURE_READY=1
    break
  fi
  sleep 0.02
done
if [[ ${CAPTURE_READY} -ne 1 ]]; then
  kill -INT "${CAPTURE_PID}" 2>/dev/null || true
  wait "${CAPTURE_PID}" 2>/dev/null || true
  rm -f -- "${PID_FILE}"
  echo "tcpdump readiness deadline exceeded" >&2
  exit 5
fi
echo "capture started for ${TRIAL_ID}; exact target=${EXPECTED_PACKETS} records"
