#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"

test -f data/security-run/COMPLETE
test ! -e data/security-validation.json
test ! -e rdinp-composition-security-server-v1-result.tar.gz

export RDINP_SECURITY_OUTPUT_ROOT="$ROOT/data/security-run"
node ./scripts/validate_composition_vectors.js
python3 ./validate_security_run.py \
  --source ./data/security-run \
  --output ./data/security-validation.json
python3 -c 'import json; d=json.load(open("data/security-validation.json")); assert d["valid"] and not d["errors"]'

tar -czf rdinp-composition-security-server-v1-result.tar.gz \
  data/security-run data/security-validation.json study-manifest.json

bytes=$(wc -c < rdinp-composition-security-server-v1-result.tar.gz)
sha256=$(sha256sum rdinp-composition-security-server-v1-result.tar.gz | awk '{print $1}')
entries=$(tar -tzf rdinp-composition-security-server-v1-result.tar.gz | wc -l)
echo "result-bytes=$bytes"
echo "result-sha256=$sha256"
echo "result-entries=$entries"
echo "RDINP COMPOSITION SECURITY VALIDATION AND PACKAGING: PASS"

