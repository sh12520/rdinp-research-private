# V3-B0 / v3b2 host-integration prototype v1

Status: local software prototype only; unfrozen and not a formal run package.

The current research artifacts are:

- [v3b2 wire protocol draft v1](v3b2-wire-protocol-draft-v1.md)
- [research design and preregistration gates v1](v3b2-research-design-and-preregistration-gates-v1.md)
- [updated size/deadline calculation candidate v1](v3b2-size-deadline-calculation-candidate-v1.json)
- [V3-B2 to RDINP V0.4 reconciliation note](v3b2-to-resource-intent-pilot-design-v0.md)
- [host-integration status v4](host-integration-status-v4.md)

This prototype connects the existing V3-B0 clock-candidate builder to the
v3b2 chunked-finalize ledger/UDP endpoint. It demonstrates that a 25-sample
transcript can be semantically bound to the server's prior probe ledger,
converted into the existing candidate-certificate object, transferred in
bounded chunks, reassembled, and hash-checked without sending the old single
large `B0_FINALIZE_REQUEST` datagram.

## Local checks

Run on the workstation with the installed Python 3.13 environment:

```powershell
D:\Anaconda3\python.exe -m unittest discover -v
D:\Anaconda3\python.exe -m py_compile rdinp_v3b2_clock_candidate_issuer.py rdinp_v3b2_udp_phase_client.py rdinp_v3b2_server_router.py rdinp_v3b2_server_bridge.py rdinp_v3b2_finalize_client.py test_clock_candidate_transfer_loopback.py test_host_candidate_runner_loopback.py test_host_candidate_splice_static.py test_v3b2_design_calculation_candidate.py
$hostSources = (Get-ChildItem .\host-candidate\common -Filter '*.py').FullName
D:\Anaconda3\python.exe -m py_compile $hostSources
```

All network tests bind only `127.0.0.1`. They exercise a deterministic
in-process relay that either drops copy ordinals 1 and 2 in both directions or
forwards all copies, the router boundary, and the cloned host client/server
main loops with a synthetic one-observation plan. Probe records are synthetic
fixtures with correctly bound legacy request/response hashes. No cross-host
execution, tcpdump, Linux host runner, or qualification run is included.

Earlier checkpoint: 33 tests passed (21 transfer/software tests, one actual
cloned host-runner localhost smoke, 7 static splice guardrails, and 4 design
artifact consistency checks). The current local suite has 44 passing tests,
including the later wire-vector, authentication-size, and deadline/inventory
consistency checks. Coverage
includes candidate issue through chunked finalize, no-loss ACK-copy
deduplication, expired-deadline no-send, legacy-version router bypass, and
tampered probe-evidence rejection before certificate construction, plus
routing late ACK copies during a legacy phase wait with exact UDP peer binding.
A reusable client orchestrator is exercised through BEGIN, 25-SAMPLE batch,
COMMIT, seven chunk GETs, digest/evidence checks and one fail-closed ABORT that
correctly reports COMMITTED_TOO_LATE after post-commit local validation failure,
plus the preregistered BEGIN→ABORT branch with no sample transmission and
rejection of malformed samples before BEGIN. It also checks per-copy client
event records with payload hashes.
Phase timeout and transfer lease overrides that diverge from the preregistered
profile are rejected locally.
Failure diagnostics distinguish a commit ACK proving COMMITTED, an explicit
negative commit ACK, a commit attempt with unknown outcome, and a commit not
attempted. They include the transfer identity, registered logical-operation
count, physical datagrams actually sent/received, completed phase timings, and
the ABORT terminal state. Tests cover both post-commit validation failure and
an expired deadline that produces no sends. A deterministic localhost fault
that drops every COMMIT ACK confirms the client records commit outcome as
unknown while the server reports COMMITTED_TOO_LATE / COMMITTED for ABORT.
Phase-response failures also retain the precise phase identity and make only
the single configured ABORT group. A separate modeled loss that suppresses
all SAMPLE ACKs confirms ABORTED before COMMIT, while all 25 sample operations
remain recorded server-side.
The software path issued and reassembled a 2,303-byte candidate in 7 chunks;
largest observed UDP application payload in the transfer loopback was 961
bytes. A separate maximum-field serialization test measures the largest legal
certificate-chunk response at 997 bytes (ceiling: 1,000). These are local
software checks only—not target-host deadlines, WCET, network-loss, PMTU, or
reliability claims.

`rdinp_v3b2_server_bridge.py` supplies the legacy server's pre-version-gate
dispatch hook, registers existing probe state, emits the exact endpoint ACK
bytes, and records request/response/disposition events. `host-candidate/common/`
is a disposable clone of the prior attempt-3 host source with that server splice
and the client replacement applied. The original attempt-3 directory and its
evidence remain untouched. Static tests check splice order, probe-state
registration, fail-closed rejection of the oversized legacy finalize route,
absence of the removed legacy finalize implementation, and client placement
before lifecycle observations. This clone is not yet a frozen or runnable
package: the copied plan still pins the original source
hashes, and its manifests, validator, wrapper, capture parser, and build IDs
have not been revised.
The client phase helper emits optional per-copy send/receive events, including
payload hashes, copy ordinals, operation identity and collector status.
`rdinp_v3b2_finalize_client.py` owns the complete bounded finalize transaction,
including the single ABORT attempt and explicit reporting of its observed
terminal state. All phase deadlines share one transfer-lease deadline fixed
before BEGIN; BEGIN, SAMPLE_BATCH, COMMIT, CERTIFICATE_GET, and ABORT cannot
reset or extend the five-second lease. `rdinp_v3b2_udp_phase_client.py` emits one triplicate group per logical request,
never resends an operation, keeps response collectors across later phases to
classify late equivalent ACK copies (including when the legacy client receive
loop is waiting on lifecycle control), rejects responses from an unexpected
UDP peer, fails on conflicts/unmatched responses, loads the full schema
validator once. The current unfrozen candidate uses 351-byte certificate
chunks, a maximum of 187 chunks, and a 2,575-operation client registry (2,574
planned candidate operations plus one post-reassembly ABORT reserve). This
replaces the v8 wire-shape assumptions: its 384-byte chunks can exceed the
1,000-byte payload ceiling when the host-generated `probeId` is at its legal
73-character maximum. The v8 plan and hashes remain untouched and are not
compatible with these candidate changes. A separately versioned plan and
manifest must preregister the revised identity, chunk, and operation bounds
before any formal run.
`rdinp_v3b2_server_router.py` routes only v3b2 finalize request types and lets
the caller's single-threaded receive loop emit the endpoint's three ACK payloads
contiguously. The router is inserted only into the disposable `host-candidate`
clone; the user's actual Linux host runner has not been changed.

## What remains before a host-runner candidate

1. Independently review the disposable server/client splice, especially
   COMMIT accounting, collector retention, and the additional emergency ABORT
   capacity; resolve review findings before freezing.
2. Integrate terminal/abort accounting and evidence fields into both host
   runners, the preregistered variable chunk-count formulas, relay counters,
   capture parser, manifests, and new source/build hashes. Do not reuse any
   v3b0 frozen build hash.
3. Run the complete package regression/differential suite on Windows Python
   3.13 and Linux Python 3.12.4, without installing dependencies as part of a
   formal run.
4. Separately validate target-host queue-buffer behavior, capture process
   ownership, BPF/fragment policy, PMTU, bounded termination, and processing /
   deadline margin. Only then prepare a separately named preregistered host
   package and request human review before any formal run.

The host-runner gate remains blocked. Only workstation localhost tests and
static inspection of the disposable clone were run. No server or Windows
formal runner was started, no remote files were changed, and no formal result
is claimed. See `host-integration-status-v4.md` for the current stage,
version-consistency blocker, schema-checked maximum-wire-vector ledger,
updated wire-size correction, and remaining qualification gates. See
`6g-intent-protocol-relevance-bridge-v1.md` for the strict boundary between
this clock-transaction sub-study and the thesis's resource-intent-negotiation
claim and the next resource-intent pilot; see `v3b2-trust-boundary-review-v1.md`
for the current authentication gap. Status v3 is retained as historical progress.
