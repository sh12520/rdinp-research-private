# RDINP V3-B0 Capture Supervisor Candidate v3

Status: local candidate only. It is not installed, target-tested, integrated into a versioned host runner, or authorized for a canary/formal qualification run.

## Changes from v2

Code review found that v2 used synchronous `sudo` subprocess calls without a command timeout for status-directory creation, status reads, control requests, and cleanup. Those calls could block outside the capture state machine's monotonic readiness/stop deadlines.

V3 routes every synchronous privileged utility call through `_run_privileged_command`, which applies a fixed 3-second subprocess timeout. The fake-backend suite also checks that all blocking `sudo` utility entry points use that wrapper and that callers cannot override its timeout. The fixed packet filter remains byte-for-byte equal to the candidate profile: both UDP ports 46071/46072 plus non-initial IPv4 fragments.

This is a per-command timeout, not a proof of one global wall-clock bound. Repeated status calls and abort/cleanup calls add to elapsed time; target Linux measurements and a reviewed end-to-end bound remain open. If the kernel does not reap tcpdump after SIGKILL (for example, an uninterruptible task), the privileged parent deliberately remains waiting rather than orphaning the child. No absolute OS cleanup bound is claimed.

## Preserved safety and evidence boundary

- The unprivileged caller opens PCAP/log output files exclusively and passes them as file descriptors; the root helper does not open caller-selected output paths.
- Only a root-owned tcpdump executable and the fixed command/filter profile are accepted.
- The privileged parent validates boot ID, PID, process start ticks, executable, and argv before signaling its child; the ordinary user never signals a PID directly.
- Readiness is a valid PCAP global header plus tcpdump's `listening on` line; it does not prove packet delivery or complete capture.
- A future evidence validator must still reject fragments, truncation, unexpected records, counter mismatches, nonzero kernel drops, or missing terminal markers.
- This local check does not run Linux `/proc`, sudo, tcpdump, libpcap, sockets, packet capture, namespaces, or either endpoint.

## Next gates

1. Run the packaged target-Linux unprivileged preflight and record Python/tcpdump/libpcap versions, 21-test result, and exact BPF `-ddd` result.
2. Independently test the timeout/error paths on the target without a formal matrix, then review root-owned install paths and sudo policy before any privileged canary.
3. Integrate only into a new runner version; do not alter historical V2 runners/evidence.
4. Keep owner decisions D1-D11, runtime `D`/`Rmax`/possible `Q_latch` bounds, endpoint implementation evidence, approval provenance, and final plan identity unresolved.

The capture filter intentionally includes non-initial fragments for diagnosis; the candidate profile still treats any captured fragment as a failed host attempt. This note does not qualify that filter on the target kernel.
