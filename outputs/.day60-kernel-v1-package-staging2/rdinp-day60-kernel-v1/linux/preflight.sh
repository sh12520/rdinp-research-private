#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "${ROOT}"

if [[ ${EUID} -eq 0 ]]; then
  echo "preflight must run as the ordinary project owner" >&2
  exit 2
fi

for command in ip tc iptables conntrack tcpdump sha256sum tar /usr/bin/python3; do
  command -v "${command}" >/dev/null || { echo "missing command: ${command}" >&2; exit 3; }
done

/usr/bin/python3 --version
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 ./verify_manifest.py .

while IFS= read -r source; do
  PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 - "${source}" <<'PY'
import sys
from pathlib import Path
path = Path(sys.argv[1])
compile(path.read_text(encoding="utf-8"), str(path), "exec")
PY
done < <(find . -type f -name '*.py' -not -path './data/*' | sort)

while IFS= read -r script; do
  bash -n "${script}"
done < <(find ./linux -maxdepth 1 -type f -name '*.sh' | sort)

PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest -v ./test_kernel_package.py
(
  cd linux
  PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest -v ./test_ledger.py
)

if [[ -e data/kernel-matrix ]] && find data/kernel-matrix -mindepth 1 -maxdepth 1 -print -quit | grep -q .; then
  echo "data/kernel-matrix must be absent or empty" >&2
  exit 4
fi
[[ ! -e data/kernel-validation.json ]] || { echo "unexpected validation output" >&2; exit 5; }
[[ ! -e rdinp-day60-kernel-composition-result.tar.gz ]] || { echo "unexpected result archive" >&2; exit 6; }

echo "DAY60 KERNEL COMPOSITION UNPRIVILEGED PREFLIGHT: PASS"
echo "The privileged gate must still confirm that rdinp60-c, rdinp60-r and rdinp60-s do not exist."
