#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 || $# -ne 0 ]]; then
  echo "usage via sudo from ordinary account: $0" >&2
  exit 2
fi
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(cd -- "${SCRIPT_DIR}/.." && pwd)
DATA_DIR="${PROJECT_ROOT}/data"
OUTPUT_DIR="${DATA_DIR}/kernel-calibration"
OWNER_UID=${SUDO_UID:-}
OWNER_GID=${SUDO_GID:-}
[[ -n ${OWNER_UID} && -n ${OWNER_GID} && ${OWNER_UID} -ne 0 ]] || { echo "invoke using sudo from ordinary account" >&2; exit 2; }
if [[ -d ${OUTPUT_DIR} ]] && find "${OUTPUT_DIR}" -mindepth 1 -maxdepth 1 -print -quit | grep -q .; then
  echo "refusing to run: output directory is not empty" >&2
  exit 6
fi
for namespace in rdinp32-c rdinp32-r rdinp32-s; do
  if ip netns list | awk '{print $1}' | grep -Fxq "${namespace}"; then
    echo "refusing to run: namespace exists: ${namespace}" >&2
    exit 7
  fi
done

mkdir -p -- "${OUTPUT_DIR}"
SETUP_STARTED=0
finish() {
  status=$?
  if [[ ${SETUP_STARTED} -eq 1 ]]; then bash "${SCRIPT_DIR}/cleanup-netns.sh" || true; fi
  chown "${OWNER_UID}:${OWNER_GID}" "${DATA_DIR}" || true
  chown -R "${OWNER_UID}:${OWNER_GID}" "${OUTPUT_DIR}" || true
  exit "${status}"
}
trap finish EXIT
bash "${SCRIPT_DIR}/setup-netns.sh"
SETUP_STARTED=1
bash "${SCRIPT_DIR}/run-calibration-matrix.sh" "${OUTPUT_DIR}"
bash "${SCRIPT_DIR}/cleanup-netns.sh"
SETUP_STARTED=0
chown "${OWNER_UID}:${OWNER_GID}" "${DATA_DIR}"
chown -R "${OWNER_UID}:${OWNER_GID}" "${OUTPUT_DIR}"
trap - EXIT
echo "V3 INJECTOR CALIBRATION V2 MATRIX: COMPLETE"
