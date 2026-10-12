#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
test -f data/HOST-SUCCESS
test -f data/host-run.meta
test -f data/server/server-summary.json
test -f data/relay/relay-summary.json
test -f data/capture/capture-summary.json
test -f data/capture/qualification.pcap

ARCHIVE=rdinp-v3b0-clock-host-evidence.tar.gz
SIDECAR=${ARCHIVE}.sha256
TEMP_ARCHIVE=${ARCHIVE}.partial
TEMP_SIDECAR=${SIDECAR}.partial
test ! -e "$ARCHIVE"
test ! -e "$SIDECAR"
test ! -e "$TEMP_ARCHIVE"
test ! -e "$TEMP_SIDECAR"
tar --exclude='__pycache__' --exclude='*.pyc' -czf "$TEMP_ARCHIVE" \
  data qualification-plan.json study-manifest.json
sha256sum "$TEMP_ARCHIVE" | sed "s#${TEMP_ARCHIVE}#${ARCHIVE}#" > "$TEMP_SIDECAR"
mv "$TEMP_ARCHIVE" "$ARCHIVE"
mv "$TEMP_SIDECAR" "$SIDECAR"
stat -c 'bytes=%s path=%n' "$ARCHIVE"
cat "$SIDECAR"
echo 'RDINP V3-B0 CLOCK HOST EVIDENCE PACKAGING: PASS'
