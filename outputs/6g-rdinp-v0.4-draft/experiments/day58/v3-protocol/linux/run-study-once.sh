#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 || $# -ne 0 ]]; then
  echo "usage as root: $0" >&2
  exit 2
fi

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(cd -- "${SCRIPT_DIR}/.." && pwd)
OUTPUT_DIR="${PROJECT_ROOT}/data/kernel-matrix"
OWNER_UID=${SUDO_UID:-}
OWNER_GID=${SUDO_GID:-}

if [[ -z ${OWNER_UID} || -z ${OWNER_GID} || ${OWNER_UID} -eq 0 ]]; then
  echo "invoke with sudo from the ordinary experimental account" >&2
  exit 2
fi
if [[ -d ${OUTPUT_DIR} ]] && find "${OUTPUT_DIR}" -mindepth 1 -maxdepth 1 -print -quit | grep -q .; then
  echo "refusing to run: output directory is not empty" >&2
  exit 6
fi
for namespace in rdinp33-c rdinp33-r rdinp33-s; do
  if ip netns list | awk '{print $1}' | grep -Fxq "${namespace}"; then
    echo "refusing to run: namespace already exists: ${namespace}" >&2
    exit 7
  fi
done

mkdir -p -- "${OUTPUT_DIR}"
SETUP_STARTED=0
finish() {
  status=$?
  if [[ ${SETUP_STARTED} -eq 1 ]]; then
    bash "${SCRIPT_DIR}/cleanup-netns.sh" || true
  fi
  chown -R "${OWNER_UID}:${OWNER_GID}" "${OUTPUT_DIR}" || true
  exit "${status}"
}
trap finish EXIT

bash "${SCRIPT_DIR}/setup-netns.sh"
SETUP_STARTED=1
bash "${SCRIPT_DIR}/run-matrix.sh" "${OUTPUT_DIR}"
bash "${SCRIPT_DIR}/cleanup-netns.sh"
SETUP_STARTED=0
chown -R "${OWNER_UID}:${OWNER_GID}" "${OUTPUT_DIR}"
trap - EXIT

echo "DAY58 V3 PROTOCOL PRIVILEGED MATRIX: COMPLETE"
echo "No validation claim has been made; run validate-and-package.sh as the ordinary user."
