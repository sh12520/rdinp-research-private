#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 || $# -ne 6 ]]; then
  echo "usage as root: $0 output_dir trial_id scenario replicate client_port expected_pcap_records" >&2
  exit 2
fi
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
OUTPUT_DIR=$1
TRIAL_ID=$2
SCENARIO=$3
REPLICATE=$4
CLIENT_PORT=$5
EXPECTED_PCAP_RECORDS=$6
SERVER_PORT=49200

[[ ${TRIAL_ID} =~ ^D59-RS-(STABLE_FEASIBLE|STABLE_INFEASIBLE|EPOCH_BEFORE_RESERVE|EPOCH_AFTER_RESERVE)-R[1-3]$ ]] || { echo "invalid trial id" >&2; exit 2; }
[[ ${SCENARIO} =~ ^(STABLE_FEASIBLE|STABLE_INFEASIBLE|EPOCH_BEFORE_RESERVE|EPOCH_AFTER_RESERVE)$ ]] || { echo "invalid scenario" >&2; exit 2; }
[[ ${REPLICATE} =~ ^[1-3]$ ]] || { echo "invalid replicate" >&2; exit 2; }
[[ ${CLIENT_PORT} =~ ^495[0-9]{2}$ ]] || { echo "invalid client port" >&2; exit 2; }
[[ ${EXPECTED_PCAP_RECORDS} =~ ^(8|16)$ ]] || { echo "invalid expected PCAP count" >&2; exit 2; }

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

case "${SCENARIO}" in
  STABLE_FEASIBLE|EPOCH_AFTER_RESERVE)
    EXPECTED_OUTCOME=RESOURCE_COMMITTED
    EXPECTED_REASON=COMMIT_APPLIED
    CALCULATED_PCAP=16
    ;;
  STABLE_INFEASIBLE)
    EXPECTED_OUTCOME=RESOURCE_REJECTED
    EXPECTED_REASON=INSUFFICIENT_RESOURCES
    CALCULATED_PCAP=8
    ;;
  EPOCH_BEFORE_RESERVE)
    EXPECTED_OUTCOME=RESOURCE_REJECTED
    EXPECTED_REASON=RESOURCE_EPOCH_CHANGED_INFEASIBLE
    CALCULATED_PCAP=8
    ;;
esac
[[ ${EXPECTED_PCAP_RECORDS} -eq ${CALCULATED_PCAP} ]] || { echo "PCAP oracle mismatch" >&2; exit 7; }

printf '{"trialId":"%s","scenario":"%s","replicate":%s,"clientPort":%s,"serverPort":%s,"expectedOutcome":"%s","expectedReason":"%s","expectedPcapPacketCount":%s}\n' \
  "${TRIAL_ID}" "${SCENARIO}" "${REPLICATE}" "${CLIENT_PORT}" "${SERVER_PORT}" "${EXPECTED_OUTCOME}" "${EXPECTED_REASON}" "${EXPECTED_PCAP_RECORDS}" \
  >"${OUTPUT_DIR}/${TRIAL_ID}.meta.json"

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

ip netns exec rdinp59-s /usr/bin/python3 "${SCRIPT_DIR}/resource_agent.py" \
  --trial-id "${TRIAL_ID}" --scenario "${SCENARIO}" --port "${SERVER_PORT}" \
  --database "${OUTPUT_DIR}/${TRIAL_ID}.sqlite" \
  --ledger-log "${OUTPUT_DIR}/${TRIAL_ID}.ledger.jsonl" \
  --resource-events "${OUTPUT_DIR}/${TRIAL_ID}.resource-events.jsonl" \
  --snapshot "${OUTPUT_DIR}/${TRIAL_ID}.sqlite-snapshot.json" \
  >"${OUTPUT_DIR}/${TRIAL_ID}.server.jsonl" 2>&1 &
SERVER_PID=$!
SERVER_READY=0
for _ in $(seq 1 250); do
  if ! kill -0 "${SERVER_PID}" 2>/dev/null; then
    wait "${SERVER_PID}" || true
    cat "${OUTPUT_DIR}/${TRIAL_ID}.server.jsonl" >&2 || true
    echo "resource agent exited before readiness" >&2
    exit 4
  fi
  if grep -q '"event": "SERVER_READY"' "${OUTPUT_DIR}/${TRIAL_ID}.server.jsonl"; then
    SERVER_READY=1
    break
  fi
  sleep 0.02
done
[[ ${SERVER_READY} -eq 1 ]] || { echo "resource agent readiness deadline exceeded" >&2; exit 5; }

set +e
ip netns exec rdinp59-c /usr/bin/python3 "${SCRIPT_DIR}/client_agent.py" \
  --trial-id "${TRIAL_ID}" --scenario "${SCENARIO}" --client-port "${CLIENT_PORT}" --server-port "${SERVER_PORT}" \
  >"${OUTPUT_DIR}/${TRIAL_ID}.client.jsonl" 2>&1
CLIENT_RC=$?
set -e

SERVER_COMPLETE=0
for _ in $(seq 1 250); do
  if ! kill -0 "${SERVER_PID}" 2>/dev/null; then
    SERVER_COMPLETE=1
    break
  fi
  sleep 0.02
done
if [[ ${SERVER_COMPLETE} -ne 1 ]]; then
  echo "resource agent completion deadline exceeded" >&2
  exit 5
fi
wait "${SERVER_PID}"
SERVER_PID=''
bash "${SCRIPT_DIR}/stop-capture.sh" "${OUTPUT_DIR}" "${TRIAL_ID}" "${EXPECTED_PCAP_RECORDS}"
CAPTURE_ACTIVE=0
trap - EXIT

if [[ ${CLIENT_RC} -ne 0 ]]; then
  cat "${OUTPUT_DIR}/${TRIAL_ID}.client.jsonl" >&2 || true
  echo "client failed for ${TRIAL_ID} with exit ${CLIENT_RC}" >&2
  exit "${CLIENT_RC}"
fi
echo "Day59 resource semantics trial executed: ${TRIAL_ID}"
