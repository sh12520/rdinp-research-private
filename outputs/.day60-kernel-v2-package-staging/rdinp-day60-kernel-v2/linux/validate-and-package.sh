#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "${ROOT}"

if [[ ${EUID} -eq 0 ]]; then
  echo "validation must run as the ordinary project owner" >&2
  exit 2
fi

EVIDENCE=data/kernel-matrix
VALIDATION=data/kernel-validation.json
RESULT=rdinp-day60-kernel-composition-result.tar.gz
[[ -d ${EVIDENCE} ]] || { echo "missing evidence directory" >&2; exit 3; }
META_COUNT=$(find "${EVIDENCE}" -maxdepth 1 -type f -name '*.meta.json' | wc -l)
[[ ${META_COUNT} -eq 72 ]] || { echo "expected 72 metadata files; found ${META_COUNT}" >&2; exit 4; }
[[ ! -e ${VALIDATION} ]] || { echo "refusing to overwrite validation" >&2; exit 5; }
[[ ! -e ${RESULT} ]] || { echo "refusing to overwrite result archive" >&2; exit 6; }
[[ -w data ]] || { echo "data directory is not writable by the ordinary user" >&2; exit 7; }

PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 ./validate_kernel_matrix.py "${EVIDENCE}" --output "${VALIDATION}"
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 - "${VALIDATION}" <<'PY'
import json
import sys
from pathlib import Path
document = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if document.get("valid") is not True or document.get("errors") != []:
    raise SystemExit("validation did not produce valid=true and errors=[]")
PY

tar -czf "${RESULT}" study-manifest.json candidate-plan.json matrix-plan.json "${EVIDENCE}" "${VALIDATION}"
echo "result-bytes=$(stat -c %s "${RESULT}")"
sha256sum "${RESULT}"
echo "DAY60 KERNEL COMPOSITION VALIDATION AND PACKAGING: PASS"
