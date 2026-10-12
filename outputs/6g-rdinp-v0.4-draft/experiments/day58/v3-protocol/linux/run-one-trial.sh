#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 || $# -ne 8 ]]; then
  echo "usage as root: $0 output_dir trial_id B REQUEST|RESPONSE IN_BOUND|B_PLUS_ONE replicate client_port expected_pcap_records" >&2
  exit 2
fi

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
OUTPUT_DIR=$1
TRIAL_ID=$2
B=$3
DIRECTION=$4
CONTRACT_CASE=$5
REPLICATE=$6
CLIENT_PORT=$7
EXPECTED_PCAP_RECORDS=$8
SERVER_PORT=49110

[[ ${TRIAL_ID} =~ ^D58V3-B[0-2]-(REQUEST|RESPONSE)-(IN_BOUND|B_PLUS_ONE)-R[1-3]$ ]] || { echo "invalid trial id" >&2; exit 2; }
[[ ${B} =~ ^[0-2]$ ]] || { echo "B must be 0, 1 or 2" >&2; exit 2; }
[[ ${DIRECTION} == REQUEST || ${DIRECTION} == RESPONSE ]] || { echo "invalid direction" >&2; exit 2; }
[[ ${CONTRACT_CASE} == IN_BOUND || ${CONTRACT_CASE} == B_PLUS_ONE ]] || { echo "invalid contract case" >&2; exit 2; }
[[ ${REPLICATE} =~ ^[1-3]$ ]] || { echo "replicate must be 1, 2 or 3" >&2; exit 2; }
[[ ${CLIENT_PORT} =~ ^494[0-9]{2}$ ]] || { echo "invalid client port" >&2; exit 2; }
[[ ${EXPECTED_PCAP_RECORDS} =~ ^[1-9][0-9]*$ ]] || { echo "invalid expected PCAP count" >&2; exit 2; }

mkdir -p -- "${OUTPUT_DIR}"
OUTPUT_DIR=$(cd -- "${OUTPUT_DIR}" && pwd)
shopt -s nullglob
EXISTING=("${OUTPUT_DIR}/${TRIAL_ID}."*)
if (( ${#EXISTING[@]} > 0 )); then
  printf 'refusing to overwrite stale trial evidence:\n' >&2
  printf '  %s\n' "${EXISTING[@]}" >&2
  exit 6
fi
shopt -u nullglob

ATTEMPTS=$((B + 1))
if [[ ${CONTRACT_CASE} == IN_BOUND ]]; then
  DROP_COUNT=${B}
  EXPECTED_OUTCOME=RESPONSE_ACCEPTED
else
  DROP_COUNT=${ATTEMPTS}
  EXPECTED_OUTCOME=ASSUMPTION_BOUND_EXCEEDED
fi
if [[ ${DIRECTION} == REQUEST ]]; then
  if [[ ${CONTRACT_CASE} == IN_BOUND ]]; then
    CALCULATED_PCAP_RECORDS=$((B + 4))
  else
    CALCULATED_PCAP_RECORDS=${ATTEMPTS}
  fi
else
  if [[ ${CONTRACT_CASE} == IN_BOUND ]]; then
    CALCULATED_PCAP_RECORDS=$((3 * B + 4))
  else
    CALCULATED_PCAP_RECORDS=$((3 * ATTEMPTS))
  fi
fi
[[ ${EXPECTED_PCAP_RECORDS} -eq ${CALCULATED_PCAP_RECORDS} ]] || {
  echo "expected PCAP count mismatch: supplied=${EXPECTED_PCAP_RECORDS} calculated=${CALCULATED_PCAP_RECORDS}" >&2
  exit 7
}

printf '{"trialId":"%s","B":%s,"direction":"%s","contractCase":"%s","replicate":%s,"clientPort":%s,"serverPort":%s,"dropCount":%s,"expectedOutcome":"%s","expectedPcapPacketCount":%s}\n' \
  "${TRIAL_ID}" "${B}" "${DIRECTION}" "${CONTRACT_CASE}" "${REPLICATE}" "${CLIENT_PORT}" "${SERVER_PORT}" "${DROP_COUNT}" "${EXPECTED_OUTCOME}" "${EXPECTED_PCAP_RECORDS}" \
  >"${OUTPUT_DIR}/${TRIAL_ID}.meta.json"

bash "${SCRIPT_DIR}/apply-token-bucket-loss.sh" "${DIRECTION}" "${DROP_COUNT}" "${CLIENT_PORT}" "${SERVER_PORT}"
bash "${SCRIPT_DIR}/start-capture.sh" "${OUTPUT_DIR}" "${TRIAL_ID}" "${EXPECTED_PCAP_RECORDS}"

SERVER_PID=''
CAPTURE_ACTIVE=1
cleanup_runtime() {
  if [[ -n ${SERVER_PID} ]]; then
    kill -TERM "${SERVER_PID}" 2>/dev/null || true
    wait "${SERVER_PID}" 2>/dev/null || true
  fi
  if [[ ${CAPTURE_ACTIVE} -eq 1 && -f ${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.pid ]]; then
    bash "${SCRIPT_DIR}/stop-capture.sh" "${OUTPUT_DIR}" "${TRIAL_ID}" "${EXPECTED_PCAP_RECORDS}" || true
  fi
}
trap cleanup_runtime EXIT

ip netns exec rdinp33-s /usr/bin/python3 "${SCRIPT_DIR}/udp_trial_server.py" >"${OUTPUT_DIR}/${TRIAL_ID}.server.jsonl" 2>&1 &
SERVER_PID=$!
SERVER_READY=0
for _ in $(seq 1 250); do
  if ! kill -0 "${SERVER_PID}" 2>/dev/null; then
    wait "${SERVER_PID}" || true
    cat "${OUTPUT_DIR}/${TRIAL_ID}.server.jsonl" >&2 || true
    echo "UDP server exited before readiness" >&2
    exit 4
  fi
  if grep -q '"event": "SERVER_READY"' "${OUTPUT_DIR}/${TRIAL_ID}.server.jsonl"; then
    SERVER_READY=1
    break
  fi
  sleep 0.02
done
[[ ${SERVER_READY} -eq 1 ]] || { echo "UDP server readiness deadline exceeded" >&2; exit 5; }

set +e
ip netns exec rdinp33-c /usr/bin/python3 "${SCRIPT_DIR}/udp_absolute_client.py" \
  --transmission-id "${TRIAL_ID}" \
  --client-port "${CLIENT_PORT}" \
  --bounded-losses "${B}" \
  --retry-ms 50 --success-ms 30 --j-send-ms 20 --j-recv-ms 20 --j-guard-ms 20 \
  >"${OUTPUT_DIR}/${TRIAL_ID}.client.jsonl" 2>&1
CLIENT_RC=$?
set -e

kill -TERM "${SERVER_PID}" 2>/dev/null || true
wait "${SERVER_PID}" 2>/dev/null || true
SERVER_PID=''
bash "${SCRIPT_DIR}/stop-capture.sh" "${OUTPUT_DIR}" "${TRIAL_ID}" "${EXPECTED_PCAP_RECORDS}"
CAPTURE_ACTIVE=0
trap - EXIT

if [[ ${CLIENT_RC} -ne 0 ]]; then
  echo "client failed for ${TRIAL_ID} with exit ${CLIENT_RC}" >&2
  exit "${CLIENT_RC}"
fi
echo "v3 protocol trial executed for ${TRIAL_ID}"
