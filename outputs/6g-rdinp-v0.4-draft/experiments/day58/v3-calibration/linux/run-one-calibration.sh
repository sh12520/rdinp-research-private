#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 || $# -ne 6 ]]; then
  echo "usage as root: $0 output_dir trial_id N REQUEST|RESPONSE replicate client_port" >&2
  exit 2
fi
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
OUTPUT_DIR=$1
TRIAL_ID=$2
N=$3
DIRECTION=$4
REPLICATE=$5
CLIENT_PORT=$6
SERVER_PORT=49010
[[ ${TRIAL_ID} =~ ^[A-Za-z0-9._-]{1,64}$ ]] || { echo "invalid trial id" >&2; exit 2; }
[[ ${N} =~ ^[0-3]$ ]] || { echo "N must be 0..3" >&2; exit 2; }
[[ ${DIRECTION} == REQUEST || ${DIRECTION} == RESPONSE ]] || { echo "invalid direction" >&2; exit 2; }
[[ ${REPLICATE} =~ ^[1-3]$ ]] || { echo "replicate must be 1..3" >&2; exit 2; }
mkdir -p -- "${OUTPUT_DIR}"
OUTPUT_DIR=$(cd -- "${OUTPUT_DIR}" && pwd)
shopt -s nullglob
EXISTING=("${OUTPUT_DIR}/${TRIAL_ID}."*)
if (( ${#EXISTING[@]} > 0 )); then
  echo "refusing to overwrite stale calibration evidence" >&2
  exit 6
fi
shopt -u nullglob

printf '{"trialId":"%s","N":%s,"direction":"%s","replicate":%s,"clientPort":%s,"serverPort":%s,"attempts":4}\n' \
  "${TRIAL_ID}" "${N}" "${DIRECTION}" "${REPLICATE}" "${CLIENT_PORT}" "${SERVER_PORT}" \
  >"${OUTPUT_DIR}/${TRIAL_ID}.meta.json"
bash "${SCRIPT_DIR}/apply-token-bucket-loss.sh" "${DIRECTION}" "${N}" "${CLIENT_PORT}" "${SERVER_PORT}"
bash "${SCRIPT_DIR}/start-capture.sh" "${OUTPUT_DIR}" "${TRIAL_ID}"

SERVER_PID=''
CAPTURE_ACTIVE=1
cleanup_runtime() {
  if [[ -n ${SERVER_PID} ]]; then
    kill -TERM "${SERVER_PID}" 2>/dev/null || true
    wait "${SERVER_PID}" 2>/dev/null || true
  fi
  if [[ ${CAPTURE_ACTIVE} -eq 1 && -f ${OUTPUT_DIR}/${TRIAL_ID}.tcpdump.pid ]]; then
    bash "${SCRIPT_DIR}/stop-capture.sh" "${OUTPUT_DIR}" "${TRIAL_ID}" || true
  fi
}
trap cleanup_runtime EXIT

ip netns exec rdinp32-s /usr/bin/python3 "${SCRIPT_DIR}/udp_calibration_server.py" >"${OUTPUT_DIR}/${TRIAL_ID}.server.jsonl" 2>&1 &
SERVER_PID=$!
READY=0
for _ in $(seq 1 250); do
  if ! kill -0 "${SERVER_PID}" 2>/dev/null; then
    cat "${OUTPUT_DIR}/${TRIAL_ID}.server.jsonl" >&2 || true
    exit 4
  fi
  if grep -q '"event": "SERVER_READY"' "${OUTPUT_DIR}/${TRIAL_ID}.server.jsonl"; then READY=1; break; fi
  sleep 0.02
done
[[ ${READY} -eq 1 ]] || { echo "server readiness deadline exceeded" >&2; exit 5; }

ip netns exec rdinp32-c /usr/bin/python3 "${SCRIPT_DIR}/udp_calibration_client.py" \
  --trial-id "${TRIAL_ID}" --client-port "${CLIENT_PORT}" \
  >"${OUTPUT_DIR}/${TRIAL_ID}.client.jsonl" 2>&1
kill -TERM "${SERVER_PID}" 2>/dev/null || true
wait "${SERVER_PID}" 2>/dev/null || true
SERVER_PID=''
bash "${SCRIPT_DIR}/stop-capture.sh" "${OUTPUT_DIR}" "${TRIAL_ID}"
CAPTURE_ACTIVE=0
trap - EXIT
echo "calibration trial executed: ${TRIAL_ID}"
