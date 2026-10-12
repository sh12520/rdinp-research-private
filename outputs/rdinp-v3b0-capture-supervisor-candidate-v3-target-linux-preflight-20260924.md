# V3-B0 Capture Supervisor v3 — Target-Linux Unprivileged Preflight

This step runs local unit tests and asks the installed tcpdump to compile the fixed filter. It must not use `sudo`, launch capture, open sockets, create namespaces, run a trial, integrate the helper, or start the formal matrix.

## Transfer and verify

Transfer `rdinp-v3b0-capture-supervisor-candidate-v3-20260924.tar.gz` to `/home/apple` using SFTP. Paste the exact SHA-256 reported by Codex; do not guess it.

```bash
cd /home/apple
set -euo pipefail
ARCHIVE=/home/apple/rdinp-v3b0-capture-supervisor-candidate-v3-20260924.tar.gz
EXPECTED='<paste the exact SHA-256 reported by Codex>'
actual=$(sha256sum "$ARCHIVE" | awk '{print $1}')
printf 'actual-sha256=%s\n' "$actual"
test "$actual" = "$EXPECTED"
TARGET=/home/apple/rdinp-v3b0-capture-supervisor-candidate-v3
test ! -e "$TARGET"
mkdir "$TARGET"
tar -xzf "$ARCHIVE" -C "$TARGET"
cd "$TARGET/outputs"
```

If the hash differs or the target exists, stop without overwriting, moving, or deleting anything.

## Run the unprivileged checks

```bash
set -euo pipefail
python3 --version
python3 -B -m unittest -v test_rdinp_v3b0_capture_supervisor_v3.py
/usr/sbin/tcpdump --version
/usr/sbin/tcpdump --help 2>&1 | grep -F -- '--immediate-mode'
/usr/sbin/tcpdump -ddd 'ip proto 17 and (udp port 46071 or udp port 46072 or (ip[6:2] & 0x1fff != 0))' >/dev/null
printf 'V3-B0 CAPTURE SUPERVISOR V3 UNPRIVILEGED PREFLIGHT: PASS\n'
```

`-ddd` compiles the filter and exits; it is not a live capture. If any command fails, stop and report the original error—do not retry with sudo. Report Python, tcpdump/libpcap versions, test count, help-check, and filter-compile result. Passing this step does not establish runtime timeout behavior, process identity behavior, packet delivery, filter/link-type fidelity, protocol timing bounds, or formal eligibility.
