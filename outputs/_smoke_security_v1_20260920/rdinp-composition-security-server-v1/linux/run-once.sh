#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"

test ! -e data/security-run
mkdir -p data/security-run
printf '%s\n' "startedAt=$(date -u +%Y-%m-%dT%H:%M:%SZ)" > data/security-run/run.meta

export RDINP_SECURITY_OUTPUT_ROOT="$ROOT/data/security-run"
node ./scripts/generate_composition_vectors.js
node ./scripts/validate_composition_vectors.js

printf '%s\n' "completedAt=$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> data/security-run/run.meta
printf '%s\n' "RDINP COMPOSITION SECURITY SERVER RUN: COMPLETE" > data/security-run/COMPLETE
echo "RDINP COMPOSITION SECURITY SERVER RUN: COMPLETE"

