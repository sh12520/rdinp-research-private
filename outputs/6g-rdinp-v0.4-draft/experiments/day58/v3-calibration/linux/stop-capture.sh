#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 || $# -ne 2 ]]; then
  echo "usage as root: $0 output_directory trial_id" >&2
  exit 2
fi
OUTPUT_DIR=$1
TRIAL_ID=$2
PID_FILE="${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.pid"
PCAP_FILE="${OUTPUT_DIR}/${TRIAL_ID}.pcap"
[[ -f ${PID_FILE} ]] || { echo "missing capture pid" >&2; exit 3; }
PID=$(<"${PID_FILE}")
[[ ${PID} =~ ^[0-9]+$ ]] || { echo "invalid capture pid" >&2; exit 3; }

PREVIOUS=0
STABLE=0
READY=0
for _ in $(seq 1 125); do
  SIZE=$(stat -c %s -- "${PCAP_FILE}" 2>/dev/null || echo 0)
  if (( SIZE > 24 )); then
    if (( SIZE == PREVIOUS )); then STABLE=$((STABLE + 1)); else STABLE=0; fi
    if (( STABLE >= 2 )); then READY=1; break; fi
  fi
  PREVIOUS=${SIZE}
  sleep 0.02
done
kill -INT "${PID}" 2>/dev/null || true
wait "${PID}" 2>/dev/null || true
rm -f -- "${PID_FILE}"
ip netns exec rdinp32-r tc -s qdisc show >"${OUTPUT_DIR}/${TRIAL_ID}.tc-stats.txt"
ip netns exec rdinp32-r iptables -nvxL RDINP_V3C2 >"${OUTPUT_DIR}/${TRIAL_ID}.iptables-stats.txt"
ip netns exec rdinp32-r conntrack -L -p udp >"${OUTPUT_DIR}/${TRIAL_ID}.conntrack.txt" 2>&1 || true
if (( READY != 1 )); then
  cat "${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.log" >&2 || true
  echo "capture drain deadline exceeded" >&2
  exit 4
fi
echo "capture stopped for ${TRIAL_ID}: ${SIZE} bytes"
