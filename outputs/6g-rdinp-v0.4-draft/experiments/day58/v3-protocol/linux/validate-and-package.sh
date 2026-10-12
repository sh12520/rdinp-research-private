#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -eq 0 || $# -ne 0 ]]; then
  echo "usage as ordinary user: $0" >&2
  exit 2
fi

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(cd -- "${SCRIPT_DIR}/.." && pwd)
OUTPUT_DIR="${PROJECT_ROOT}/data/kernel-matrix"
VALIDATION="${PROJECT_ROOT}/data/matrix-validation.json"
RESULT_ARCHIVE="/home/apple/rdinp-day58-v3-protocol-result.tar.gz"

[[ -d ${OUTPUT_DIR} ]] || { echo "missing evidence directory: ${OUTPUT_DIR}" >&2; exit 3; }
[[ ! -e ${VALIDATION} ]] || { echo "refusing to overwrite: ${VALIDATION}" >&2; exit 6; }
[[ ! -e ${RESULT_ARCHIVE} ]] || { echo "refusing to overwrite: ${RESULT_ARCHIVE}" >&2; exit 6; }

cd -- "${PROJECT_ROOT}"
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 ./validate_matrix.py ./data/kernel-matrix --output ./data/matrix-validation.json
tar --exclude='__pycache__' --exclude='*.pyc' -czf "${RESULT_ARCHIVE}" \
  ./data/kernel-matrix ./data/matrix-validation.json ./study-manifest.json

stat -c 'result-bytes=%s' -- "${RESULT_ARCHIVE}"
sha256sum -- "${RESULT_ARCHIVE}"
echo "DAY58 V3 PROTOCOL VALIDATION AND PACKAGING: PASS"
