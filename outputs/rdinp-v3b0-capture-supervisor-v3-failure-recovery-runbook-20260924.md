# RDINP V3-B0 Capture Supervisor v3 — Failure Recovery Runbook

Date: 2026-09-24  
Status: review-only operational note. It is not part of the hashed v3 candidate archive, has not been tested on the target Linux host, and does not authorize a canary or formal run.

## Purpose and hard boundary

Use this only after the v3 supervisor has been reviewed, installed at a root-owned non-writable absolute path, and integrated into a new versioned runner. Do not use it to control the historical V2 attempt-3 runner or an unrelated `tcpdump` process.

The supervisor deliberately keeps the privileged helper as the parent of `tcpdump`. If the kernel does not reap the child after `SIGKILL` (for example, an uninterruptible `D`-state task), the helper records `FAILED` and waits for the child rather than exiting and orphaning it. Therefore the supervisor has bounded stop stages and per-command timeouts, but **no global wall-clock cleanup guarantee** in this condition. The caller must fail the host attempt, preserve the status directory and evidence, and must not emit `HOST-SUCCESS` or start a retry.

## Before a run

1. Run the package's unprivileged target-Linux preflight exactly once and retain its output.
2. In the separately authorized runner gate, confirm no `rdinp-v3b0-capture.*` status directory or matching supervisor/tcpdump instance is left from an earlier attempt. Do not infer that a process is gone from a closed terminal or an elapsed wait.
3. Record the absolute root-owned supervisor path, interpreter path, runner PID, output directory, and expected capture identity. Do not invoke a mutable workspace copy through `sudo`.

## If `start()` or `stop()` raises

1. Stop the study orchestration immediately. Do not rerun a trial, matrix, preflight, or validator to “see whether it works.” Preserve the PCAP, tcpdump log, runner log, exception text, and the handle/status-directory identity.
2. If the original runner still has the supervisor handle, use its read-only status API to inspect `status.json` and launcher liveness. Keep the entire handle until the supervisor launcher is confirmed exited; a missing `HOST-SUCCESS` is a failure, not a reason to synthesize one.
3. On the target Linux host, inspect only the private status directory named by that handle and the exact child identity recorded in `status.json` (boot ID, PID, start ticks, executable, and argv). Example read-only checks, after substituting the recorded path and PID:

   ```sh
   status_dir=/run/rdinp-v3b0-capture.REPLACE_WITH_RECORDED_SUFFIX
   child_pid=REPLACE_WITH_RECORDED_PID
   sudo -n cat "$status_dir/status.json"
   sudo -n ps -o pid,ppid,user,stat,wchan:32,etime,args -p "$child_pid"
   sudo -n cat "/proc/$child_pid/cmdline" | tr '\0' ' '
   ```

   A PID match alone is insufficient; compare boot ID, start ticks, resolved executable, and the complete argv. Do not use `kill`, `pkill`, `killall`, or a broad process-name match.
4. If and only if the status confirms the exact private v3 capture and its root helper is still active, an operator may request the next single stop stage using the reviewed helper's fixed mode. Substitute the exact root-owned paths installed and approved by the server administrator:

   ```sh
   python_path=/usr/bin/python3
   supervisor_py=/usr/local/libexec/rdinp-v3b0/rdinp_v3b0_capture_supervisor_v3.py
   sudo -n "$python_path" "$supervisor_py" --_privileged-control "$status_dir" SIGINT
   ```

   Use `SIGTERM` or `SIGKILL` only as the next individual stage after its prior timeout and a fresh status/identity check. The helper validates the status directory and creates a single-use control marker; successful command exit only means the marker was created. Re-read status and verify the actual child state after each stage. Do not send all three stages at once.
5. If status reaches `FAILED` with `tcpdump-survived-kill`, the helper has intentionally not been reaped. Preserve the status directory and stop here. Do not remove status files, start another trial, or declare cleanup. Escalate to the server administrator for a host-level recovery decision; no automatic reboot or destructive cleanup is authorized by this runbook.
6. Only after the actual child and supervisor launcher have exited, may the new runner call the supervisor's fixed cleanup operation. Cleanup success must be verified before any host-success marker. If cleanup fails, retain the directory and report failure.

## Required failure record

Record the original error, UTC time, host boot ID, runner/supervisor/child PID identities, `status.json`, `tcpdump.log` counters, PCAP size and digest, each requested stop stage and observed response, whether the child was reaped, whether the status directory was cleaned, and the final host-run classification. Mark the attempt `HOST_FAILURE` / `CAPTURE_CLEANUP_UNCONFIRMED` as applicable; never treat missing or stale status as success.

## Evidence boundary

This runbook explains fail-closed recovery for the v3 candidate. It does not prove `/proc`, sudo FD inheritance, tcpdump exit/reap, target BPF behavior, namespace cleanup, D/Rmax/Q-latch bounds, endpoint correctness, or cross-host qualification. Those remain separate target-host gates. The v3 candidate archive remains unchanged; this runbook is a separate review artifact.
