# RDINP V3-B0 v3b2 host-runner implementation gates — v1

Date: 2026-09-24  
Purpose: prepare the Windows-client/Linux-server implementation without starting a cross-host run. This is a design and acceptance checklist, not a frozen operational runbook.

## 1. Evidence boundary and motivation

The v2 attempt-3 host processes completed their application exchanges, but the strict PCAP validator rejected the capture. The archived PCAP had 204 records and tcpdump reported 204 captured / 204 received / 0 kernel drops; six first IPv4 fragments had `MF=1`, offset 0, and no noninitial fragments were present. The relay log tied them to three 14.4 KB finalize requests and three 2.9–3.0 KB replies. The `udp port 46071` filter therefore did not preserve the complete fragmented datagrams for the validator. The report in `rdinp-v3b0-continuation-status-v5-20260924.md` contains the forensic details and source archive hash.

v3b2 addresses the data-size cause with per-sample messages, a 384-byte raw certificate chunk, and a 1,000-byte maximum UDP application payload. That makes the previous large-message fragmentation unnecessary only if the real path's effective PMTU is sufficient. It does not by itself prove capture completeness or that no fragmentation occurs under tunnel overhead.

## 2. Existing components and unimplemented boundary

| Component | Current contract | Still missing for a host run |
|---|---|---|
| `rdinp_v3b2_datagram_endpoint.py` | Validates and dispatches one received UDP payload into `TransferLedger`; returns either a fail-closed status, duplicate suppression, or a three-payload ACK group. | Socket lifecycle, source/session binding, queue fairness, contiguous `sendto`, process readiness and stop behavior. |
| `rdinp_v3b2_response_collector.py` | Validates identity-bound responses and marks a logical operation complete on its first valid matching copy; detects conflicting later copies. | Windows socket receive loop, operation map, one absolute monotonic deadline per phase, output/failure records and bounded abort path. |
| `TransferLedger` | Owns transfer semantics, sample/chunk indexes, fixed lease and commit/abort state. | Persistent evidence binding to the real clock-probe trial and host restart policy. |
| Prior V2 Linux wrapper | Demonstrates a server on loopback 46072, external relay on 46071, tcpdump lifecycle, readiness markers and fail-closed output gates. | Must be ported/reviewed for v3b2; it still invokes the old clock server and capture parser. |
| Prior Windows client | Demonstrates plan-bound clock-probe trials, host identity/context and one-shot output markers. | Must integrate v3b2 finalize-transfer without changing the separate clock-probe attempt schedule. |

Do not treat the earlier wrappers as v3b2-ready: the v3b2 review package intentionally contains no host runner.

## 3. Required host data path

### Linux server and relay

1. Before creating evidence, fail if the chosen output directory or any expected namespace/process state already exists. Bind the relay's external UDP endpoint and the server's loopback UDP endpoint only after exclusive port checks. The previous runner used external 46071 and loopback 46072; v3b2 must bind those values in its own manifest before reuse.
2. Start capture and verify it is alive and has initialized a PCAP header before printing server readiness. Capture must include the full registered study-flow packet set, retain original packet lengths, and record tcpdump exit status plus captured/received/dropped counters.
3. Start the server, confirm its bound socket and readiness marker, then start the relay and confirm readiness. No client should run until the user sees the explicit READY marker.
4. In the server receive loop, pass each UDP payload and the server's own local monotonic timestamp to `DatagramEndpoint.process_datagram`. For the first accepted copy, send the three returned response payloads contiguously in copyOrdinal order. For duplicate suppression, send nothing. A send error after state mutation is fatal for that trial; never invent a fresh retry group.
5. The relay must log each ingress, forward/drop decision, direction, logical identity, copy ordinal, payload length, and counter update. It must reject/record malformed envelopes rather than silently classifying them as a planned fault drop.
6. On success or failure, terminate server/relay/capture through bounded cleanup, drain the capture before SIGINT, wait for process exit, and write terminal metadata only after child exit states and evidence files are known. A failed run preserves evidence and is never automatically rerun.

The localhost integration harness requests 2 MiB send/receive buffers and drains available replies nonblocking after each eight logical sends while keeping one phase deadline. This is only a local queue-overflow guard, not a target buffer recommendation. A host runner must record the effective `SO_SNDBUF`/`SO_RCVBUF` values (the OS may cap a request), measure or bound peak queue occupancy under the registered batch, and prove zero unintended kernel receive drops without changing system-wide sysctls.

### Windows client

1. Use the exact plan/schema/manifest digests and runtime parameters recorded in the run. A clean output path is mandatory; wrapper exits before writing if it already exists.
2. Preserve the separate preregistered clock-probe attempt sequence. For a committed clock trial, serialize its 25 samples into canonical UTF-8 JSON and bind their canonical transcript digest in BEGIN/COMMIT. Never synthesize successful timing samples to fill gaps.
3. For each finalize-transfer logical operation, create its response collector before sending exactly three contiguous physical request copies (ordinals 1, 2, 3). Pipeline the registered SAMPLE_BATCH and CERTIFICATE_GET groups; do not turn them into per-item stop-and-wait.
4. Maintain one immutable absolute monotonic deadline for each phase (BEGIN 800 ms, SAMPLE_BATCH 800 ms, COMMIT 800 ms, CERTIFICATE_GET 1,000 ms). Any response can complete its operation on the first valid identity-matching copy. A phase succeeds only when every required logical response is resolved before that phase deadline.
5. If a required response is absent, do not send another application-level triplicate group for that finalize operation. Use the registered abort reserve where allowed; otherwise report `ABORT_UNCONFIRMED`, preserve diagnostics, and fail closed.
6. Reassemble certificate chunks by `chunkIndex`; enforce `certificateChunkCount`, the 65,536-byte ceiling, the 1,000-byte wire-payload maximum and final certificate SHA-256. Bind the result to the source trial, attempt ordinal, client boot identity, studyRunId, trialId, probeId and transferId.

## 4. Cross-host acceptance matrix before any formal matrix

| Gate | Test | Pass evidence | Does not establish |
|---|---|---|---|
| Package parity | Verify exact package, plan, schema, vector-ledger, client-build and server-build hashes on both hosts. | Both host manifests bind the same expected digests; no source drift. | Network or timing correctness. |
| Runtime parity | Canonical wire-vector verifier and schema tests on Windows and Linux runtimes. | Same ten wire vectors and hashes; all nine v10 modules pass on the server runtime; corresponding Windows-compatible tests pass. | Host runner integration. |
| Local transport | v10 localhost UDP smoke and platform-specific loopback runner tests. | Full 171-chunk reassembly, one-copy ACK completion, dedup behavior and 1,000-byte cap. | External NIC, kernel impairment, PMTU or cross-host timing. |
| Host readiness | Ordinary-user wrapper checks fresh paths, exclusive sockets, process ownership, capture readiness and child cleanup. | READY markers only after every required listener/capture is live; failure paths exit nonzero and leave a bounded, attributable evidence tree. | A successful cross-host exchange. |
| Socket-queue resources | Read back effective send/receive socket buffers and run the maximum registered batch while recording queue/drop counters. | Effective capacities and peak occupancy fit the preregistered resource budget; no system-wide tuning is required; no unintended local drops. | Target path delay or protocol deadline satisfaction. |
| Cross-host no-fault exchange | One explicitly authorized smoke transfer between Windows and Linux using the registered UDP route. | Both sides agree on run/trial/transfer IDs, copy causes, message counts, sample digest and final certificate digest; capture and process summaries reconcile. | B=2 loss qualification or protocol timing guarantee. |
| Loss placement | Synthetic/no-production relay cases exercise legal `B=2` patterns in request and response directions, plus a `B+1` breach. | Per-direction counters match the exact pattern; legal cases complete; breach causes deterministic deadline failure; no hidden application resend. | Generic wireless reliability. |
| MTU/capture | Confirm effective path MTU including tunnel headers; use a fragment-inclusive diagnostic capture filter; reject any IP fragmentation in the registered trial capture. | Largest v3b2 datagram fits with measured headroom; all PCAP records parse; no fragment records; captured = received and dropped = 0. | Universal PMTU across other routes. |
| Timing/resources | Measure endpoint batch service and path delay under the target host load; check CPU, queue and memory limits. | Every stated bound has a conservative, preregistered margin; no use of localhost timing as WCET. | Hard real-time guarantee beyond declared measurement/fault assumptions. |
| Formal evidence | Only after all earlier gates pass, freeze the plan and authorize a coordinated one-shot matrix. | Exact trial/capture counters, valid semantic oracle, terminal states, all hashes and zero evidence-gate errors. | Broader 6G bearer guarantees outside the registered profile. |

## 5. Specific fail-closed semantics to preserve

- The B=2 proof guarantees at least one delivery in each contiguous three-copy group, not all three.
- The first accepted request copy emits one three-copy ACK group. Later same-digest copies are suppressed and do not retransmit an ACK group.
- The client completes on one schema-valid identity-matching response, but keeps conflict detection active through trial finalization.
- The finalize-transfer profile has one request group per logical operation. A missing response is handled by the fixed deadline and bounded abort/unknown outcome, not by a new retry group.
- `RESOURCE_COMMITTED`, rejection, expiry, abort and `ABORT_UNCONFIRMED` are distinct terminal semantics. Never report agreement or commit based only on a local timeout or client guess.
- Any invalid PCAP, process exit mismatch, counter mismatch, payload overflow, ID/digest mismatch, stale plan, permission error or timeout stops the run. Preserve outputs; do not clean or rerun automatically.

## 6. Immediate next action and stop condition

The immediate next action is the v10 read-only package review on the server's reported Python 3.12.4, using the guide. It performs no external UDP experiment, but the final test opens UDP sockets only on `127.0.0.1`. If `jsonschema` is missing, loopback socket creation is prohibited, or any test fails, stop and report the exact error; do not install or rerun. After a clean server review, the actual host runners still require separate implementation review and explicit Windows/server coordination before any cross-host traffic.
