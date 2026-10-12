# RDINP V3-B0 Capture Supervisor — Candidate Note

Status: local design/test candidate only. Not integrated into a versioned host runner, not installed on the Linux server, and not authorized or ready for a formal host run.

## Failure evidence this candidate addresses

The read-only review of the V2 attempt-3 archive found two independent capture-path defects:

1. The port-only BPF capture filter recorded first IPv4 fragments carrying UDP headers but omitted non-initial fragments, so large UDP datagrams could not be reconstructed from the PCAP.
2. The old wrapper retained and signaled the `sudo` launcher PID rather than owning the tcpdump child lifecycle. Its stop/wait path was not bounded, and a wrapper could remain waiting after the client finished.

The archived attempt is still invalid; this candidate does not repair or reinterpret its evidence.

## Candidate contract

- Construct one fixed tcpdump argv profile: immediate mode, full snap length, unbuffered packet writes, no name resolution, and a BPF expression that retains the target UDP port plus non-initial IPv4 fragments.
- Require capture readiness to have both a recognized 24-byte classic-PCAP global header and tcpdump's `listening on` line. This means “capture started,” not “expected packets were captured”; packet count, trial identity, payload, and cross-layer evidence remain final-validator duties.
- Start a root supervisor as a direct parent of tcpdump. The supervisor owns the `Popen` child handle and records PID, boot ID, start ticks, executable, and argv. The ordinary-user controller never signals a PID directly.
- Request stop with one-use root-owned control markers. The root parent checks child identity before applying bounded SIGINT → SIGTERM → SIGKILL escalation, then publishes the child's exit code, signal history, and terminal status.
- Require the caller to explicitly supply the tcpdump exit code(s) accepted by the target-run contract. Do not assume that SIGINT returns code 0 until the target tcpdump version is tested.
- If the root supervisor does not exit within its deadline, fail closed and preserve the private status directory for diagnosis; do not kill the launcher in a way that could orphan tcpdump.
- If the kernel has not reaped tcpdump after SIGKILL (for example, while the process is in uninterruptible I/O sleep), the root parent remains blocked in `wait()` instead of exiting and orphaning the child. The ordinary controller still reports its own bounded stop failure and does not clean the root status directory. This rare OS-level state has no asserted absolute completion bound.
- The unprivileged caller creates PCAP/log files exclusively with no-follow semantics and passes them as stdout/stderr. The root helper does not open caller-selected filesystem paths.
- The privileged helper accepts only a root-owned tcpdump executable under root-owned, non-group/world-writable parent directories and the fixed argv shape. The backend also requires the sudo executable, Python interpreter, helper file, and their parent directories to be root-owned and non-group/world-writable.

## Local checks completed

The stdlib-only candidate and fake-backend tests passed 16/16 tests under the local Anaconda Python 3.13.9. The tests cover bounded escalation, child identity mismatch, readiness timeout, launcher timeout preservation, spontaneous child exit, exit-code rejection, PCAP/readiness checks, command-profile validation, and fragment-aware filter construction. Both Python files were compiled in memory without writing bytecode.

The capture BPF's fragment-offset test follows the documented IPv4 fragment-offset field semantics: the `ip[6:2] & 0x1fff` mask selects the 13-bit fragment offset, while offset zero includes unfragmented packets and first fragments. The `udp port` branch retains target-port packets whose UDP header is present; the second branch retains non-initial IPv4 fragments. This deliberately broadens capture to non-initial IPv4 fragments on the selected interface. IPv6 fragmentation is not covered. See [pcap-filter(7)](https://man7.org/linux/man-pages/man7/pcap-filter.7.html).

## Blocking validation before any host run

1. Freeze/hash the candidate source and integrate it only into a new versioned runner; do not patch the historical V2 runner or attempt-3 evidence.
2. Install the helper, interpreter, and tcpdump at explicitly reviewed root-owned, non-writable paths. The candidate backend refuses a user-writable helper copy when called through sudo.
3. On the target Linux host, verify the exact tcpdump/libpcap versions and compile the exact filter without starting a capture. The documented `--immediate-mode` behavior is platform/library-dependent and must be checked against the installed version; see [tcpdump(1)](https://man7.org/linux/man-pages/man1/tcpdump.1.html).
4. Run a separate non-formal capture canary on both hosts, with a deliberately fragmented IPv4 UDP payload, and confirm every IP fragment is present, the PCAP is readable, the trial payload is reconstructable, and tcpdump's SIGINT exit code and counters match the chosen acceptance rule.
5. Verify process ownership/argv, startup timeout, stop escalation, failure status preservation, and cleanup on the actual Linux/Python 3.6.9 environment. The local fake-backend tests do not validate `/proc`, `sudo`, stdout inheritance through sudo, tcpdump, or kernel behavior.
6. Reconcile raw PCAP, endpoint events, relay counters, and host ledger before deciding whether any new qualification run is eligible.
7. Keep all V3-B0 owner decisions, timing bounds, plan identity, and two-host coordination gates open until separately resolved. This note grants no experiment authorization.
