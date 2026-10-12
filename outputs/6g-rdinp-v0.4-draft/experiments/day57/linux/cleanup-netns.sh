#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo "cleanup-netns.sh requires root/NET_ADMIN" >&2
  exit 2
fi

for namespace in rdinp-c rdinp-r rdinp-s; do
  if ip netns list | awk '{print $1}' | grep -Fxq "${namespace}"; then
    ip netns delete "${namespace}"
  fi
done

echo "RDINP Day57 namespaces removed"
