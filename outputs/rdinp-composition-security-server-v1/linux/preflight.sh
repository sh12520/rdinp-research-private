#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"

command -v node >/dev/null
command -v python3 >/dev/null
command -v tar >/dev/null

node_major=$(node -p "Number(process.versions.node.split('.')[0])")
test "$node_major" -ge 16
python3 -c 'import sys; assert sys.version_info >= (3, 6)'

python3 ./verify_manifest.py .
node --check ./lib/rdinp_crypto.js
node --check ./scripts/generate_composition_vectors.js
node --check ./scripts/validate_composition_vectors.js
python3 -m py_compile ./verify_manifest.py ./validate_security_run.py
bash -n ./linux/preflight.sh ./linux/run-once.sh ./linux/validate-and-package.sh

test ! -e data/security-run
test ! -e data/security-validation.json
test ! -e rdinp-composition-security-server-v1-result.tar.gz

echo "node=$(node --version)"
echo "python=$(python3 --version 2>&1)"
echo "RDINP COMPOSITION SECURITY UNPRIVILEGED PREFLIGHT: PASS"

