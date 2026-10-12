#!/usr/bin/env bash
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

export PYTHONDONTWRITEBYTECODE=1

/usr/bin/python3 ./verify_manifest.py .
/usr/bin/python3 ./verify_plan.py ./v3b0-clock-plan.json
/usr/bin/python3 -m unittest discover -s tests -p 'test_*.py' -v
/usr/bin/python3 - <<'PY'
from pathlib import Path
count = 0
for path in Path('.').rglob('*.py'):
    compile(path.read_text(encoding='utf-8'), str(path), 'exec')
    count += 1
print('compiled=%d' % count)
PY

if find . -type f \( -name '*.pyc' -o -name '*.pyo' \) -print -quit | grep -q .; then
  echo 'compiled cache files are forbidden' >&2
  exit 20
fi

if find linux windows -maxdepth 1 -type f \( -iname 'run-*' -o -iname 'run_*' \) -print -quit | grep -q .; then
  echo 'formal runner unexpectedly present' >&2
  exit 21
fi

echo 'RDINP V3-B0 COMPOSABLE CLOCK DESIGN PREFLIGHT: PASS'
echo 'FORMAL NETWORK RUN: BLOCKED'
echo 'V3-B COMPOSITION RUN: BLOCKED'
