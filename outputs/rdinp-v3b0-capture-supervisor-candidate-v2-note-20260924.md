# RDINP V3-B0 Capture Supervisor Candidate v2

Status: local candidate only. It is not installed or executed on the Linux server, is not integrated into a versioned host runner, and does not authorize a qualification run.

## Correction from v1

Review against `rdinp-v3b0-qualification-candidate-profile-v1-20260924.json` found that capture supervisor v1 filtered only UDP port 46071. The V3-B0 candidate profile requires capture of both UDP ports 46071 and 46072, plus non-initial IPv4 fragments, using the exact filter:

```text
ip proto 17 and (udp port 46071 or udp port 46072 or (ip[6:2] & 0x1fff != 0))
```

V2 changes the builder and privileged-helper allowlist to accept only this fixed profile; it cannot silently fall back to one port or accept arbitrary commands. The candidate profile also says any fragment invalidates a host attempt: the broad fragment branch exists to preserve diagnostic evidence, not to make fragmented traffic pass. The protocol profile source is packaged and its filter is checked byte-for-byte by a regression test.

This corrects capture scope only. It does not change the candidate protocol, retry/deadline assumptions, owner decisions, or the invalid status of the V2 attempt-3 archive.

## Retained supervisor contract

- Readiness requires both a recognized PCAP global header and tcpdump's `listening on` line; this does not prove that packets were captured.
- A privileged parent owns the tcpdump child handle, verifies boot ID/PID/start ticks/executable/argv, and applies requested signals only to that child after identity validation.
- Stop is attempted through one-use control files with bounded SIGINT/TERM/KILL escalation. The controller does not signal a PID directly and does not kill a launcher when its wait deadline expires.
- The ordinary user creates exclusive no-follow PCAP/log files and passes them as standard streams; the privileged helper never opens caller-selected paths.
- The helper permits only root-owned tcpdump and fixed capture argv, and refuses user-writable helper/interpreter/executable path trees.
- After SIGKILL, if the kernel has not reaped the child, the root parent remains waiting rather than exiting and orphaning tcpdump. The caller reports bounded failure while the helper/status remain; this rare kernel state has no claimed absolute cleanup bound.
- Application validation must still reject any IPv4 fragment, truncation, unexplained packet, nonzero kernel drop, count mismatch, or absent host terminal marker.

The BPF fragment-offset reasoning follows the documented IPv4 fragment-offset field: offset zero includes unfragmented packets and first fragments; the `!= 0` branch preserves non-initial fragments for diagnosis. This is a filter-design inference, not a target-kernel test. See [pcap-filter(7)](https://man7.org/linux/man-pages/man7/pcap-filter.7.html).

## Evidence completed

Under local Anaconda Python 3.13.9, 18 fake-backend/static-contract tests pass. A direct test compares the generated filter to the machine candidate profile exactly. The local test does not execute Linux `/proc`, sudo, tcpdump, libpcap, packet capture, a UDP socket, or server/client endpoint code.

## Gates still open

1. Run the packaged unprivileged server preflight; compile the exact BPF expression with the installed target tcpdump and report target versions. Do not capture packets in that step.
2. Before sudo integration, stage the pinned helper/interpreter under reviewed root-owned, non-group/world-writable paths, and integrate it into a new versioned runner.
3. In a separately approved infrastructure canary, verify both ports, actual interface/link type, exact child argv/PID, bounded stop behavior, tcpdump exit code, complete fragmented-PCAP retention, and fragment-rejection gate.
4. Keep D1-D11, target `D`/`Rmax`/possible `Q_latch`, Windows/server implementation proof, and final plan/release identity unresolved until their evidence and research-owner decisions exist.

No server access, sudo, namespace, capture, formal matrix, or result packaging occurred in producing v2.
