#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -eq 0 || $# -ne 0 ]]; then
  echo "usage as ordinary user: $0" >&2
  exit 2
fi

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(cd -- "${SCRIPT_DIR}/.." && pwd)
OUTPUT_DIR="${PROJECT_ROOT}/data/kernel-matrix"
PYTHON_BIN=/usr/bin/python3

for command in ip tc iptables conntrack tcpdump sha256sum tar stat; do
  command -v "${command}" >/dev/null 2>&1 || { echo "missing command: ${command}" >&2; exit 3; }
done
[[ -x ${PYTHON_BIN} ]] || { echo "missing executable: ${PYTHON_BIN}" >&2; exit 3; }

"${PYTHON_BIN}" -c 'import sys; assert sys.version_info[:2] >= (3, 6), sys.version; print(sys.version)'
for source in "${SCRIPT_DIR}/udp_absolute_client.py" "${SCRIPT_DIR}/udp_trial_server.py" "${PROJECT_ROOT}/validate_matrix.py" "${PROJECT_ROOT}/verify_manifest.py"; do
  "${PYTHON_BIN}" -m py_compile "${source}"
done
for script in "${SCRIPT_DIR}"/*.sh; do
  bash -n "${script}"
done
"${PYTHON_BIN}" "${PROJECT_ROOT}/test_day58_package.py"
"${PYTHON_BIN}" "${PROJECT_ROOT}/verify_manifest.py" "${PROJECT_ROOT}"

if [[ -d ${OUTPUT_DIR} ]] && find "${OUTPUT_DIR}" -mindepth 1 -maxdepth 1 -print -quit | grep -q .; then
  echo "refusing to proceed: ${OUTPUT_DIR} is not empty" >&2
  exit 6
fi

echo "DAY58 UNPRIVILEGED PREFLIGHT: PASS"
echo "The privileged gate must still verify that rdinp-c, rdinp-r and rdinp-s do not exist."
