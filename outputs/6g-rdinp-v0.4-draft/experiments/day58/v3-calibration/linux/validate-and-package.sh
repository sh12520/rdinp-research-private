#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -eq 0 || $# -ne 0 ]]; then
  echo "usage as ordinary user: $0" >&2
  exit 2
fi
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(cd -- "${SCRIPT_DIR}/.." && pwd)
VALIDATION="${PROJECT_ROOT}/data/calibration-validation.json"
RESULT="/home/apple/rdinp-day58-v3-calibration-20260917-v2-result.tar.gz"
[[ -d ${PROJECT_ROOT}/data/kernel-calibration ]] || { echo "missing calibration evidence" >&2; exit 3; }
[[ ! -e ${VALIDATION} ]] || { echo "refusing to overwrite validation" >&2; exit 6; }
[[ ! -e ${RESULT} ]] || { echo "refusing to overwrite result" >&2; exit 6; }
cd -- "${PROJECT_ROOT}"
/usr/bin/python3 ./validate_calibration.py ./data/kernel-calibration --output ./data/calibration-validation.json
tar -czf "${RESULT}" ./data/kernel-calibration ./data/calibration-validation.json ./study-manifest.json
stat -c 'result-bytes=%s' "${RESULT}"
sha256sum "${RESULT}"
echo "V3 INJECTOR CALIBRATION V2 VALIDATION: PASS"
