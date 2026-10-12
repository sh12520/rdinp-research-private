# RDINP V3-B0 continuation status v8

Date: 2026-09-24  
Status: v3b2 candidate at local self-contained implementation review; **unfrozen, not cross-host qualified, and no formal matrix authorized or run**.

## Current stage

The candidate has a closed schema and canonical wire vectors, transfer state machine, B=2 loss/deadline/resource model, preregistration candidate, socketless endpoint/response collector, and full-size certificate simulations. The local integration gap is now tested with real UDP sockets on `127.0.0.1`. Candidate v11 remains review-only; this work does not complete or qualify the final 6G intention-negotiation protocol.

## Local integration coverage

- Test: `test_rdinp_v3b2_udp_loopback_integration.py`.
- Full batched flow: BEGIN + 25 SAMPLE + COMMIT + 171 CERTIFICATE_GET logical operations.
- Deterministic in-process relay drops request/response copy ordinals 1 and 2 and forwards ordinal 3.
- 1,188 physical protocol datagrams offered across both directions; all 198 logical responses collected and schema-validated, including 171 successful chunk responses; every UDP payload <=1,000 bytes; all 65,536 certificate bytes reassembled with the expected SHA-256.
- The client services ready responses nonblocking after every eight logical sends; it does not wait for those responses or restart the phase watchdog. All operations in a phase share one local test watchdog.
- The test requests 2 MiB send/receive socket buffers to avoid the localhost harness becoming a default-queue overflow test. These are harness settings only, not protocol/host requirements; effective server buffer size and peak queue occupancy remain unmeasured.
- Local Python 3.13.9 test: pass. It is functional localhost evidence only, not an RTT, WCET, throughput, PMTU, packet-capture, kernel/netem, or cross-host result.

## Normative ACK-copy wording corrected

Draft v4 fixes the earlier draft v3 phrase that conflated ledger idempotency with retransmitting an ACK. For one triplicate logical request group, the first valid copy dispatches once and emits one three-copy ACK group; later same-digest physical copies are suppressed without another ACK group. The client completes on its first matching ACK and does not issue a second application-level finalize-transfer group. The correction changes no schema, retry budget, preregistration identity, or aggregate count.

## Self-contained timing-model input

The earlier v9 isolated replay exposed an external evidence dependency. The model now uses a bundled minimal three-row projection, `rdinp-v3b0-attempt3-trial-times-v1-20260924.json`, with only trial IDs/elapsed times and source JSONL SHA-256 `07756e846cea6064e056e1faa33897ff018442979ae77ade464c0b5ce88550f9`; full client evidence is not copied into the bundle.

## Verification results

- Candidate manifest v14: 26 payloads, exact byte count/SHA checks pass.
- Canonical verifier: `valid=true`, 10 vectors and 1,000-byte maximum; plan/schema/wire-ledger digests match on Python 3.13.9 and 3.14.4.
- Nine-module suite on Python 3.13.9 with `jsonschema` 4.25.0: **70 passed, 0 failed** from the clean v11 staging directory.
- Python 3.11.0 pure deadline/loss and preregistration subset: **16 passed, 0 failed**. Full schema tests were not run on 3.11 because `jsonschema` is absent; no package was installed.
- v11 archive: 28 unique entries; exact manifest inventory; all 26 artifact payloads and review guide match recorded sizes/SHA; no `.pyc` or `__pycache__`; matching sidecar.

## Latest review-only package

- Archive: `rdinp-v3b0-finalize-transfer-v3b2-cross-runtime-review-only-20260924-v11.tar.gz`
- Size: 72,908 bytes
- SHA-256: `4bea30a032a402a0ad994e7a046b70e95c55c1fe4c9a5af229a998d21c598471`
- Entries: 28
- Sidecar: `rdinp-v3b0-finalize-transfer-v3b2-cross-runtime-review-only-20260924-v11.tar.gz.sha256`
- [Cross-runtime review guide](rdinp-v3b0-finalize-transfer-v3b2-cross-runtime-review-only-v11-20260924.md)
- [Candidate protocol draft v4](rdinp-v3b0-finalize-transfer-v3b2-draft-v4-20260924.md)
- [Copy-delivery semantics note v2](rdinp-v3b0-finalize-transfer-v3b2-copy-delivery-semantics-clarification-v2-20260924.md)

## Next stage and constraints

1. Transfer the v11 archive and sidecar to the server using the normal SFTP workflow. Extract into a fresh directory and run only the v11 guide's canonical verifier and nine-module read-only review. Do not install `jsonschema`; if missing or any check fails, stop and preserve output.
2. After a clean server review, implement/review real Windows-client/Linux-server runners using the candidate endpoint, collector, message deadlines and fail-closed semantics.
3. Measure target path delay, effective PMTU including tunnel overhead, actual socket-buffer limits/queue occupancy, endpoint processing bounds, fragment-inclusive capture behavior, and relay loss placement/fidelity.
4. Freeze preregistration and consider a coordinated formal matrix only after those gates have evidence and the user explicitly coordinates both hosts.

Runner design checklist: [host-runner implementation gates v1](rdinp-v3b0-host-runner-implementation-gates-v1-20260924.md).

## Remote status

The last workstation SSH attempt failed authentication before running a remote command. This turn did not upload v11, execute server commands, use `sudo`, or launch a formal experiment. All UDP test traffic stayed on localhost.
