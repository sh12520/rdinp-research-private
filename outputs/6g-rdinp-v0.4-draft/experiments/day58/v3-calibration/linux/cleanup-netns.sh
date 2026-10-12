#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo "cleanup-netns.sh requires root" >&2
  exit 2
fi
for namespace in rdinp32-c rdinp32-r rdinp32-s; do
  ip netns delete "${namespace}" 2>/dev/null || true
done
echo "RDINP v3 calibration v2 namespaces removed"
