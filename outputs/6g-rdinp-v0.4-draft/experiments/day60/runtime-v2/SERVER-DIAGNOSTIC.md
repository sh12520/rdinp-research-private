# Server diagnostic: ordinary SSH terminal

Purpose: measure the candidate UDP/SQLite runtime on the existing Linux server
before constructing the privileged kernel composition matrix. This is a new
diagnostic and does not rerun Day58 or Day59.

Upload the diagnostic archive to `/home/apple`. In the ordinary SSH shell:

```bash
(
set -euo pipefail
archive=/home/apple/rdinp-day60-b2-diagnostic-20260919.tar.gz
target=/home/apple/rdinp-day60-b2-diagnostic
test -f "$archive"
# Compare this value to the SHA-256 delivered with the archive before proceeding.
sha256sum "$archive"
test ! -e "$target"
mkdir "$target"
tar -xzf "$archive" -C "$target"
cd "$target/runtime-v2"
/usr/bin/python3 -B verify_package.py
/usr/bin/python3 -B test_ledger.py
/usr/bin/python3 -B loopback_matrix.py --output "$target/server-udp-run1"
)
```

Use a normal SSH terminal, not a sandbox that forbids UDP. No sudo, namespaces,
iptables changes or software installation are needed. If the output directory
already exists, stop and inspect it; do not delete it or choose a new name just
to obtain a passing result. Tests do not count as the future privileged matrix.

The source package has no `run-study-once.sh`: it does not run the formal kernel
matrix. After the diagnostic, report `server-udp-run1/summary.json` in full,
including any invalid trial, rather than only the last PASS line. On a runtime
exception preserve the traceback and existing evidence.

Success at this stage means the 72 UDP/SQLite diagnostic rows satisfy the
candidate application and resource checks on that host. Router PCAP, kernel
drop counters, independent-process behavior and formal deadline admission still
need their own implementation and validation before the Day60 formal run.
