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
PID_FILE="${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.pid"
PCAP_FILE="${OUTPUT_DIR}/${TRIAL_ID}.pcap"
[[ -f ${PID_FILE} ]] || { echo "missing capture pid file" >&2; exit 3; }
PID=$(<"${PID_FILE}")
[[ ${PID} =~ ^[0-9]+$ ]] || { echo "invalid capture pid" >&2; exit 3; }

# tcpdump was started with -c EXPECTED_PACKETS. Normal completion is process exit,
# not a file-size stability heuristic. The deadline remains bounded and fail-closed.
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

ip netns exec rdinp33-r tc -s qdisc show >"${OUTPUT_DIR}/${TRIAL_ID}.tc-stats.txt"
ip netns exec rdinp33-r iptables -nvxL RDINP_V3P >"${OUTPUT_DIR}/${TRIAL_ID}.iptables-stats.txt"
ip netns exec rdinp33-r conntrack -L -p udp >"${OUTPUT_DIR}/${TRIAL_ID}.conntrack.txt" 2>&1 || true

if [[ ${CAPTURE_COMPLETE} -ne 1 ]]; then
  cat "${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.log" >&2 || true
  stat -c 'partial-pcap-bytes=%s' -- "${PCAP_FILE}" >&2 2>/dev/null || true
  echo "exact capture target not reached before deadline: expected=${EXPECTED_PACKETS}" >&2
  exit 4
fi
stat -c 'capture-bytes=%s' -- "${PCAP_FILE}"
echo "capture stopped for ${TRIAL_ID}; tcpdump reached exact target=${EXPECTED_PACKETS}"
