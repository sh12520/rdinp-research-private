#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo "cleanup-netns.sh requires root/NET_ADMIN" >&2
  exit 2
fi

for namespace in rdinp33-c rdinp33-r rdinp33-s; do
  if ip netns list | awk '{print $1}' | grep -Fxq "${namespace}"; then
    ip netns delete "${namespace}"
  fi
done
echo "RDINP Day58 v3 protocol namespaces removed"
