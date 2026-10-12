#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 || $# -ne 3 ]]; then
  echo "usage as root: $0 output_directory trial_id expected_packet_records" >&2
  exit 2
fi
OUTPUT_DIR=$1
TRIAL_ID=$2
EXPECTED_PACKETS=$3
PID_FILE="${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.pid"
PCAP_FILE="${OUTPUT_DIR}/${TRIAL_ID}.pcap"
[[ -f ${PID_FILE} ]] || { echo "missing capture pid file" >&2; exit 3; }
PID=$(<"${PID_FILE}")
[[ ${PID} =~ ^[0-9]+$ ]] || { echo "invalid capture pid" >&2; exit 3; }

CAPTURE_COMPLETE=0
for _ in $(seq 1 125); do
  if ! kill -0 "${PID}" 2>/dev/null; then
    CAPTURE_COMPLETE=1
    break
  fi
  sleep 0.02
done
if [[ ${CAPTURE_COMPLETE} -ne 1 ]]; then
  kill -INT "${PID}" 2>/dev/null || true
fi
wait "${PID}" 2>/dev/null || true
rm -f -- "${PID_FILE}"

ip netns exec rdinp59-r tc -s qdisc show >"${OUTPUT_DIR}/${TRIAL_ID}.tc-stats.txt"
ip netns exec rdinp59-r iptables -nvxL RDINP_D59SEM >"${OUTPUT_DIR}/${TRIAL_ID}.iptables-stats.txt"
ip netns exec rdinp59-r conntrack -L -p udp >"${OUTPUT_DIR}/${TRIAL_ID}.conntrack.txt" 2>&1 || true

if [[ ${CAPTURE_COMPLETE} -ne 1 ]]; then
  cat "${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.log" >&2 || true
  stat -c 'partial-pcap-bytes=%s' -- "${PCAP_FILE}" >&2 2>/dev/null || true
  echo "exact capture target not reached before deadline: expected=${EXPECTED_PACKETS}" >&2
  exit 4
fi
stat -c 'capture-bytes=%s' -- "${PCAP_FILE}"
echo "capture stopped for ${TRIAL_ID}; tcpdump reached exact target=${EXPECTED_PACKETS}"
