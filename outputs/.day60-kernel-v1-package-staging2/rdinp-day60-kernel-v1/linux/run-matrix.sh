#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 || $# -ne 1 ]]; then
  echo "usage as root: $0 output_directory" >&2
  exit 2
fi
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(cd -- "${SCRIPT_DIR}/.." && pwd)
OUTPUT_DIR=$1
mkdir -p -- "${OUTPUT_DIR}"
OUTPUT_DIR=$(cd -- "${OUTPUT_DIR}" && pwd)
if find "${OUTPUT_DIR}" -mindepth 1 -maxdepth 1 -print -quit | grep -q .; then
  echo "refusing to run: output directory is not empty" >&2
  exit 6
fi
for namespace in rdinp60-c rdinp60-r rdinp60-s; do
  ip netns list | awk '{print $1}' | grep -Fxq "${namespace}" || { echo "missing namespace: ${namespace}" >&2; exit 3; }
done
cp -- "${PROJECT_ROOT}/candidate-plan.json" "${OUTPUT_DIR}/candidate-plan.json"
INDEX=0
TOTAL_EXPECTED=0
while IFS=$'\t' read -r TRIAL_ID B POSITION DIRECTION CONTRACT_CASE REPLICATE CLIENT_PORT DROP_COUNT EXPECTED_PCAP EXPECTED_OUTCOME EXPECTED_EFFECT RELEASE_DEADLINE_MS; do
  bash "${SCRIPT_DIR}/run-one-trial.sh" "${OUTPUT_DIR}" "${TRIAL_ID}" "${B}" "${POSITION}" "${DIRECTION}" \
    "${CONTRACT_CASE}" "${REPLICATE}" "${CLIENT_PORT}" "${DROP_COUNT}" "${EXPECTED_PCAP}" "${EXPECTED_OUTCOME}" "${RELEASE_DEADLINE_MS}"
  TOTAL_EXPECTED=$((TOTAL_EXPECTED + EXPECTED_PCAP))
  INDEX=$((INDEX + 1))
done < <(/usr/bin/python3 -B "${PROJECT_ROOT}/plan_tool.py" rows)
[[ ${INDEX} -eq 72 ]] || { echo "matrix size error: ${INDEX}" >&2; exit 7; }
[[ ${TOTAL_EXPECTED} -eq 648 ]] || { echo "aggregate PCAP oracle error: ${TOTAL_EXPECTED}" >&2; exit 7; }
echo "Day60 kernel matrix executed: 72 trials; expected PCAP records=648"
