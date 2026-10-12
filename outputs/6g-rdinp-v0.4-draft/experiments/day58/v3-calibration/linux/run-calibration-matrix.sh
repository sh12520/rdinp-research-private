#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 || $# -ne 1 ]]; then
  echo "usage as root: $0 output_directory" >&2
  exit 2
fi
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
OUTPUT_DIR=$1
mkdir -p -- "${OUTPUT_DIR}"
OUTPUT_DIR=$(cd -- "${OUTPUT_DIR}" && pwd)
if find "${OUTPUT_DIR}" -mindepth 1 -maxdepth 1 -print -quit | grep -q .; then
  echo "refusing to run: output directory is not empty" >&2
  exit 6
fi
for namespace in rdinp32-c rdinp32-r rdinp32-s; do
  ip netns list | awk '{print $1}' | grep -Fxq "${namespace}" || { echo "missing namespace: ${namespace}" >&2; exit 3; }
done

printf 'trialId\tN\tdirection\treplicate\tclientPort\n' >"${OUTPUT_DIR}/calibration-plan.tsv"
INDEX=0
for N in 0 1 2 3; do
  for DIRECTION in REQUEST RESPONSE; do
    for REPLICATE in 1 2 3; do
      CLIENT_PORT=$((49200 + INDEX))
      TRIAL_ID="V3CAL2-N${N}-${DIRECTION}-R${REPLICATE}"
      printf '%s\t%s\t%s\t%s\t%s\n' "${TRIAL_ID}" "${N}" "${DIRECTION}" "${REPLICATE}" "${CLIENT_PORT}" >>"${OUTPUT_DIR}/calibration-plan.tsv"
      bash "${SCRIPT_DIR}/run-one-calibration.sh" "${OUTPUT_DIR}" "${TRIAL_ID}" "${N}" "${DIRECTION}" "${REPLICATE}" "${CLIENT_PORT}"
      INDEX=$((INDEX + 1))
    done
  done
done
[[ ${INDEX} -eq 24 ]] || { echo "internal calibration size error" >&2; exit 7; }
echo "v3 injector calibration executed: 24 trials"
