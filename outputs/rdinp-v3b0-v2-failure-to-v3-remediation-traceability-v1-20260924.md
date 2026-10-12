# RDINP V3-B0 — V2 failure to V3 candidate traceability

Date: 2026-09-24  
Status: review-only traceability audit; not protocol approval, freeze, host qualification, or run authorization.

## Conclusion

The four recorded V2 failure classes are now represented in V3-B0 candidate requirements and in at least one local plan, schema/vector check, or capture-supervisor test. This is **design and local verification coverage**, not proof that the server/Windows endpoints implement the contracts. The retry/deadline rules also remain candidate semantics: owner decisions D1-D11 are open, and runtime `D`, `Rmax`, and (for terminal-latch completion) `Q_latch` remain unproven. The machine plan still says `CANDIDATE_NOT_FROZEN`, `approved=false`, and `formalHostRunAllowed=false`.

| V2 failure evidence | V3 candidate requirement and linked artifacts | Evidence now available | Still missing |
|---|---|---|---|
| `OVERSIZED_FINALIZATION_DATAGRAMS`: the V2 attempt-3 client sent 14,405–14,425-byte finalization requests and received 2,940–2,970-byte ACKs; all fragmented at the assumed MTU 1500. | Interface/preregistration split finalization into begin, per-sample, and commit operations; candidate certificate/material uses bounded chunks; canonical UDP payload is capped at 1,000 bytes before send/parse. | 35 maximal-field vectors cover 24 message types; 9 message schemas were checked; Python and PowerShell reproduced the same lengths/digests; maximum vector is 972 bytes. Vector digest: `463593e3c614e3a98b4232647cefb9e69c97af698f37f1dce28855249443408d`. | Linux Python 3.12.4 and Windows production serializer `sendto` checks; bidirectional effective-PMTU evidence; no claim that a 1,000-byte payload is safe on every path. |
| `PORT_ONLY_CAPTURE_MISSES_NONINITIAL_FRAGMENTS`: V2 filter `udp port 46071` captured 204 records, including 6 first fragments but no non-initial fragments; the strict parser rejected the PCAP. | Profile requires both ports 46071/46072 and diagnostic retention of non-initial IPv4 fragments; any captured fragment still fails the host attempt. Capture supervisor v3 fixes BPF to `ip proto 17 and (udp port 46071 or udp port 46072 or (ip[6:2] & 0x1fff != 0))`. | V3 fake-backend tests: 21/21; a test compares the generated filter to the machine profile exactly. | Target tcpdump `-ddd`, real link type/filter behavior, complete fragment capture, and a fragment-rejection canary. No capture has been started by this work. |
| `HOST_RUNNER_LIFECYCLE_OR_TERMINAL_MARKER_INCOMPLETE`: V2 host evidence had no `HOST-SUCCESS`; the prior runner could track/signal the sudo launcher instead of proving the tcpdump child exited. | Candidate profile requires actual child PID/argv identity and host success only after cleanup. Supervisor v3 makes the root helper the child’s parent, validates boot ID/PID/start ticks/exe/argv, and bounds synchronous sudo utility commands individually. | Fake-backend state-machine tests exercise identity mismatch, stop escalation, and preservation of state on timeout; v3 tests also assert every synchronous privileged utility call goes through the fixed 3-second timeout wrapper. | Linux `/proc`, sudo fd inheritance, real tcpdump exit/reap, namespace cleanup, and integration into a new versioned host runner. The per-command timeout is not a global cleanup bound; the helper may wait if the kernel cannot reap a killed process. |
| `FIXED_SEND_COUNT_CONFUSES_RETRY_WITH_FAULT_INJECTION`: expected network-loss events must not be confused with every legal retry send. | Candidate plan accounts actual attempts from the client ledger; planned injected drops are checked separately; retries do not have a fixed total-send count; every preregistered trial remains in the denominator. | Candidate-plan tests: 9/9, including explicit loss-attempt multisets, fault expansion, and source-hash checks. | Reconciliation against new, valid client/relay/host evidence after the final plan and schemas are frozen. |

## Retry/deadline requirement status

The candidate interface and preregistration distinguish the protocol's finite loss assumption from scheduler/response bounds. For candidate `B=2`, `A=9`, the worst legal path requires eight timeout-to-retry dispatches. With dispatch bound `D`, completion bound `Rmax`, and fixed deadline `9×RTO`, the strict candidate condition is `8×(RTO + D) + Rmax < 9×RTO`, equivalently `8×D + Rmax < RTO`. If D11 selects terminal-latch completion, a semantic-to-latch allowance `Q_latch` must be included in `R_completion=R_semantic+Q_latch`; absent `Q_latch` cannot be treated as zero.

The plan/profile correctly retain the blocking values as unresolved: `maxRetryDispatchLagNs=null`, `maxSuccessfulResponseLatencyNs=null`, D11 open, and the typed protocol-completion endpoint unresolved. Therefore the local finite-loss model and candidate plan do not establish an end-to-end deterministic guarantee. The alternative statistical qualification route also needs a recorded owner decision and a preregistered sample design.

## Current source identity and checks

- V2 failure archive examined: `rdinp-v3b0-attempt3-pcap-fragment-failure-20260923.tar.gz`, SHA-256 `1b129e33fa1d5d76ec7472d1f85729b3f8fa2468dcda8db03f4e4277df82d16c`.
- Interface draft SHA-256: `1c613d363252d4b0fc650c50fe1bd89cd40a8f961cd7d399e27acc4b191a707a`.
- Preregistration draft SHA-256: `1d5700354dcd5090fd12ac94fda93492589f87815a35be87946320b7ec00af89`.
- Candidate profile SHA-256: `9a15f0803a4f71194536d4ab2a406aca1c00ec85e05ca93b8c649cbb6b61c6ca`.
- Machine candidate plan SHA-256: `8af44737d318e6e6c3a37f95c2704f8ca0df74d85a64bad7c9e6f3e7bf5e7215`.
- Capture supervisor v3 bundle SHA-256: `943e91c814cb91bf846513756b3d3b1c04953c3257658f1ff845780f3925aaeb`; archive contains 9 members and its 8 source pins verify.
- Local focused regression: 36/36 tests across supervisor v3 (21), candidate plan (9), and owner-intake v2 (6). This is local review evidence only, not target execution.
- Owner-intake v2 remains blank and unapproved; it fixes D7/D11 recorder/time/evidence trace fields without choosing any option.

## Gate sequence

1. Run only the v3 target-Linux **unprivileged** preflight and return Python/tcpdump/libpcap versions, 21-test result, `--immediate-mode` presence, and BPF `-ddd` exit status.
2. Separately resolve the D1-D11 owner decisions and evidence-backed runtime-bound policy; update interface, schemas, model, plan, and hashes as a new frozen candidate.
3. After the user coordinates Windows and Linux, conduct only an explicitly approved implementation/capture canary; do not treat a successful preflight as canary or qualification.
4. Authorize a formal matrix only after all candidate semantics, runtime bounds, endpoint evidence, capture gates, source identity, and plan approval are complete.

No remote server command, `sudo`, namespace, socket, packet capture, canary, formal trial, or formal matrix was run to produce this traceability note.
