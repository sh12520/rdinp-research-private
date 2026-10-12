# RDINP V3-B0 server-runtime fixed-vector check — v2

Purpose: run the stdlib-only CJSON checker under the Linux server's own Python runtime against the latest 2026-09-24 maximum-field vectors. This is a local serializer/runtime check only. It does not run an experiment, open a socket, use `sudo`, start a protocol endpoint, check production `sendto` lengths, or qualify clock/network behavior.

## Contents and SHA-256

- `rdinp_v3b0_runtime_vector_check.py` — `9cd79e9e7b3e6f12f70059fe35e02487770949a1d541d6f39c2ec7ca44db01fa`
- `rdinp-v3b0-clock-qualification-v3-wire-bound-max-vectors-v3-20260924.json` — `463593e3c614e3a98b4232647cefb9e69c97af698f37f1dce28855249443408d`
- This README is explanatory only and is not read by the checker.

## Server steps

Upload `rdinp-v3b0-server-runtime-vector-check-v2-20260924.tar.gz` to `/home/apple`. Verify its archive hash using the value supplied with the transfer. Extract only to the new, absent directory `/home/apple/rdinp-v3b0-server-runtime-vector-check-v2-20260924`; do not extract into an existing project, experiment, or evidence directory.

Run as the ordinary user (no `sudo`):

```bash
cd /home/apple
ARCHIVE=/home/apple/rdinp-v3b0-server-runtime-vector-check-v2-20260924.tar.gz
EXPECTED_ARCHIVE_SHA256=REPLACE_WITH_ARCHIVE_SHA256_FROM_TRANSFER
TARGET=/home/apple/rdinp-v3b0-server-runtime-vector-check-v2-20260924

set -euo pipefail
actual=$(sha256sum "$ARCHIVE" | awk '{print $1}')
test "$actual" = "$EXPECTED_ARCHIVE_SHA256"
test ! -e "$TARGET"
mkdir "$TARGET"
tar -xzf "$ARCHIVE" -C "$TARGET"
cd "$TARGET"

sha256sum rdinp_v3b0_runtime_vector_check.py \
  rdinp-v3b0-clock-qualification-v3-wire-bound-max-vectors-v3-20260924.json
/usr/bin/python3 --version
test ! -e server-runtime-check-v2-20260924.json
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 ./rdinp_v3b0_runtime_vector_check.py \
  --vectors ./rdinp-v3b0-clock-qualification-v3-wire-bound-max-vectors-v3-20260924.json \
  --output ./server-runtime-check-v2-20260924.json
cat server-runtime-check-v2-20260924.json
```

The checker refuses to overwrite an existing result. If the archive hash, either input-file hash, or checker exit status differs from expectation, stop and preserve the output; do not edit the files or retry in the same target directory.

## Expected result

```text
status=PASS_PYTHON_RUNTIME_CJSON_VECTORS
canonicalization=RDINP-CJSON-1
messageTypeCount=24
instanceCount=35
maxObservedBytes=972
maxObservedTypes=[B0_TRANSFER_CHUNK]
udpPayloadCapBytes=1000
vectorsSha256=463593e3c614e3a98b4232647cefb9e69c97af698f37f1dce28855249443408d
```

The report also records the actual Python implementation/version. A pass confirms only these 35 fixed vectors under that runtime. It does not prove all legal JSON objects, production endpoint serialization, actual UDP datagram size, network fragmentation behavior, or clock/protocol qualification. Preserve and transfer `server-runtime-check-v2-20260924.json` back for hash-bound review before any next experiment is considered.

