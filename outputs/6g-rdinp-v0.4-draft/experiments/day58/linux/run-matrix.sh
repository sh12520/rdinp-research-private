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
for namespace in rdinp-c rdinp-r rdinp-s; do
  ip netns list | awk '{print $1}' | grep -Fxq "${namespace}" || { echo "missing namespace: ${namespace}" >&2; exit 3; }
done

printf 'trialId\tB\tdirection\tcontractCase\treplicate\tclientPort\n' >"${OUTPUT_DIR}/matrix-plan.tsv"
INDEX=0
for B in 0 1 2; do
  for DIRECTION in REQUEST RESPONSE; do
    for CONTRACT_CASE in IN_BOUND B_PLUS_ONE; do
      for REPLICATE in 1 2 3; do
        CLIENT_PORT=$((47100 + INDEX))
        TRIAL_ID="D58-B${B}-${DIRECTION}-${CONTRACT_CASE}-R${REPLICATE}"
        printf '%s\t%s\t%s\t%s\t%s\t%s\n' "${TRIAL_ID}" "${B}" "${DIRECTION}" "${CONTRACT_CASE}" "${REPLICATE}" "${CLIENT_PORT}" >>"${OUTPUT_DIR}/matrix-plan.tsv"
        bash "${SCRIPT_DIR}/run-one-trial.sh" "${OUTPUT_DIR}" "${TRIAL_ID}" "${B}" "${DIRECTION}" "${CONTRACT_CASE}" "${REPLICATE}" "${CLIENT_PORT}"
        INDEX=$((INDEX + 1))
      done
    done
  done
done

[[ ${INDEX} -eq 36 ]] || { echo "internal matrix size error: ${INDEX}" >&2; exit 7; }
echo "Day58 matrix executed: ${INDEX} trials"
