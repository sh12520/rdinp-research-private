#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -eq 0 || $# -ne 0 ]]; then
  echo "usage as ordinary user: $0" >&2
  exit 2
fi
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(cd -- "${SCRIPT_DIR}/.." && pwd)
OUTPUT_DIR="${PROJECT_ROOT}/data/kernel-resource-semantics"
VALIDATION="${PROJECT_ROOT}/data/resource-validation.json"
RESULT_ARCHIVE="${PROJECT_ROOT}/rdinp-day59-resource-semantics-v2-result.tar.gz"
[[ -d ${OUTPUT_DIR} ]] || { echo "missing evidence directory: ${OUTPUT_DIR}" >&2; exit 3; }
[[ ! -e ${VALIDATION} ]] || { echo "refusing to overwrite: ${VALIDATION}" >&2; exit 6; }
[[ ! -e ${RESULT_ARCHIVE} ]] || { echo "refusing to overwrite: ${RESULT_ARCHIVE}" >&2; exit 6; }
[[ -w ${PROJECT_ROOT} ]] || { echo "project root is not writable: ${PROJECT_ROOT}" >&2; exit 6; }
cd -- "${PROJECT_ROOT}"
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 ./validate_resource_matrix.py ./data/kernel-resource-semantics --output ./data/resource-validation.json
tar --exclude='__pycache__' --exclude='*.pyc' -czf "${RESULT_ARCHIVE}" \
  ./data/kernel-resource-semantics ./data/resource-validation.json ./study-manifest.json
stat -c 'result-bytes=%s' -- "${RESULT_ARCHIVE}"
sha256sum -- "${RESULT_ARCHIVE}"
echo "DAY59 RESOURCE SEMANTICS V2 VALIDATION AND PACKAGING: PASS"
