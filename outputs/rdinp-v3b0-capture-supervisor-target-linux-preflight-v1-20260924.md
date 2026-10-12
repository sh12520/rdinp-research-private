# Target-Linux Preflight for the V3-B0 Capture-Supervisor Candidate

Status: read-only/temporary-file preflight only. It does not install the helper, open a network socket, start tcpdump capture, create a namespace, run a trial, or authorize a formal experiment.

## 1. Transfer and verify the candidate archive

Transfer `rdinp-v3b0-capture-supervisor-candidate-v1-20260924.tar.gz` to `/home/apple` using SFTP. In the archive's Windows-side delivery note, use the SHA-256 printed by Codex; do not type a guessed hash.

On the server:

```bash
cd /home/apple
set -euo pipefail
ARCHIVE=/home/apple/rdinp-v3b0-capture-supervisor-candidate-v1-20260924.tar.gz
EXPECTED='<paste the exact SHA-256 reported by Codex>'
actual=$(sha256sum "$ARCHIVE" | awk '{print $1}')
printf 'actual-sha256=%s\n' "$actual"
test "$actual" = "$EXPECTED"
TARGET=/home/apple/rdinp-v3b0-capture-supervisor-candidate-v1
test ! -e "$TARGET"
mkdir "$TARGET"
tar -xzf "$ARCHIVE" -C "$TARGET"
cd "$TARGET"
```

If the hash differs or the target exists, stop and preserve the current files; do not overwrite, move, or delete anything.

## 2. Run only unprivileged package and filter checks

```bash
set -euo pipefail
python3 --version
python3 -B -m unittest -v test_rdinp_v3b0_capture_supervisor.py
/usr/sbin/tcpdump --version
/usr/sbin/tcpdump --help 2>&1 | grep -F -- '--immediate-mode'
/usr/sbin/tcpdump -ddd 'udp port 46071 or (ip and (ip[6:2] & 0x1fff != 0))' >/dev/null
printf 'V3-B0 CAPTURE CANDIDATE UNPRIVILEGED PREFLIGHT: PASS\n'
```

`-ddd` compiles the BPF expression and exits; it does not start packet capture. Do not append `-i`, do not invoke `run-host-once.sh`, and do not run any client or matrix command in this preflight.

Report the Python version, tcpdump/libpcap version, test count, whether the help check passed, and whether `-ddd` returned zero. If any command fails, stop at that point. This is still not a Linux-runtime qualification: only a non-formal fragment canary can establish that the selected interface, kernel path, tcpdump exit status, and captured fragments behave as expected.

## 3. Explicitly out of scope for this preflight

- No `sudo`, root-owned installation, namespace, interface capture, UDP client, or trial.
- No formal protocol/clock qualification and no result packaging.
- Do not copy this user-writable package source into a `sudo` invocation. A future versioned runner must first review the source pin, install the helper/interpreter/tcpdump under root-owned non-writable paths, and define a separate controlled canary with both hosts coordinated.
