# V3-B0 Capture Supervisor v2 — Target-Linux Unprivileged Preflight

This step runs unit tests and asks the installed tcpdump to compile a filter. It must not use `sudo`, start capture, open sockets, create namespaces, launch a trial, or run the formal matrix.

## Transfer and verify

Transfer `rdinp-v3b0-capture-supervisor-candidate-v2-20260924.tar.gz` to `/home/apple` using SFTP. Use the exact archive SHA-256 printed by Codex; do not guess it.

```bash
cd /home/apple
set -euo pipefail
ARCHIVE=/home/apple/rdinp-v3b0-capture-supervisor-candidate-v2-20260924.tar.gz
EXPECTED='<paste the exact SHA-256 reported by Codex>'
actual=$(sha256sum "$ARCHIVE" | awk '{print $1}')
printf 'actual-sha256=%s\n' "$actual"
test "$actual" = "$EXPECTED"
TARGET=/home/apple/rdinp-v3b0-capture-supervisor-candidate-v2
test ! -e "$TARGET"
mkdir "$TARGET"
tar -xzf "$ARCHIVE" -C "$TARGET"
cd "$TARGET/outputs"
```

If the hash differs or the target exists, stop without overwriting, moving, or deleting files.

## Run the unprivileged checks

```bash
set -euo pipefail
python3 --version
python3 -B -m unittest -v test_rdinp_v3b0_capture_supervisor_v2.py
/usr/sbin/tcpdump --version
/usr/sbin/tcpdump --help 2>&1 | grep -F -- '--immediate-mode'
/usr/sbin/tcpdump -ddd 'ip proto 17 and (udp port 46071 or udp port 46072 or (ip[6:2] & 0x1fff != 0))' >/dev/null
printf 'V3-B0 CAPTURE SUPERVISOR V2 UNPRIVILEGED PREFLIGHT: PASS\n'
```

`-ddd` prints compiled filter instructions and exits; it is not a live capture. If it fails, stop and report the exact error—do not retry with sudo during this preflight. The filter covers both registered V3-B0 UDP ports and IPv4 non-initial fragments. A later approved canary must separately prove actual filter/link-type behavior and must fail qualification if any fragment is captured.

Report Python, tcpdump/libpcap versions, test count, help-check result, and `-ddd` exit result. This check does not establish runtime timing bounds, endpoint correctness, packet delivery, or formal eligibility.
