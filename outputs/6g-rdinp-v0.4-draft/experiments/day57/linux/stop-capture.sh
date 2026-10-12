#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 || $# -ne 2 ]]; then
  echo "usage as root: $0 output_directory trial_id" >&2
  exit 2
fi

OUTPUT_DIR=$1
TRIAL_ID=$2
[[ ${TRIAL_ID} =~ ^[A-Za-z0-9._-]{1,64}$ ]] || { echo "invalid trial_id" >&2; exit 2; }
PID_FILE="${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.pid"
PCAP_FILE="${OUTPUT_DIR}/${TRIAL_ID}.pcap"
[[ -f ${PID_FILE} ]] || { echo "missing capture pid file" >&2; exit 3; }
PID=$(<"${PID_FILE}")
[[ ${PID} =~ ^[0-9]+$ ]] || { echo "invalid capture pid" >&2; exit 3; }

# tcpdump -U flushes packets already delivered by libpcap, but does not force
# the kernel/libpcap capture buffer to deliver them. Wait for a non-header PCAP
# whose size is stable for two polls before sending SIGINT. The 125 x 20 ms
# loop is a bounded 2.5 s observation drain and is outside protocol timing.
PCAP_GLOBAL_HEADER_BYTES=24
DRAIN_PREVIOUS_SIZE=0
DRAIN_STABLE_SAMPLES=0
DRAIN_READY=0
for _ in $(seq 1 125); do
  PCAP_SIZE=$(stat -c %s -- "${PCAP_FILE}" 2>/dev/null || echo 0)
  if (( PCAP_SIZE > PCAP_GLOBAL_HEADER_BYTES )); then
    if (( PCAP_SIZE == DRAIN_PREVIOUS_SIZE )); then
      DRAIN_STABLE_SAMPLES=$((DRAIN_STABLE_SAMPLES + 1))
    else
      DRAIN_STABLE_SAMPLES=0
    fi
    if (( DRAIN_STABLE_SAMPLES >= 2 )); then
      DRAIN_READY=1
      break
    fi
  fi
  DRAIN_PREVIOUS_SIZE=${PCAP_SIZE}
  sleep 0.02
done

kill -INT "${PID}" 2>/dev/null || true
wait "${PID}" 2>/dev/null || true
rm -f -- "${PID_FILE}"
ip netns exec rdinp-r tc -s qdisc show >"${OUTPUT_DIR}/${TRIAL_ID}.tc-stats.txt"
ip netns exec rdinp-r iptables -nvxL RDINP_FAULT >"${OUTPUT_DIR}/${TRIAL_ID}.iptables-stats.txt"
ip netns exec rdinp-r conntrack -L -p udp >"${OUTPUT_DIR}/${TRIAL_ID}.conntrack.txt" 2>&1 || true
if (( DRAIN_READY != 1 )); then
  cat "${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.log" >&2 || true
  echo "capture drain deadline exceeded before a stable packet record was observed" >&2
  exit 4
fi
echo "capture drain ready for ${TRIAL_ID}: ${PCAP_SIZE} bytes"
echo "capture stopped for ${TRIAL_ID}"
