# RDINP V3-B0 finalize-transfer v3b2 qualification preregistration candidate v7

Status: unfrozen local candidate; not deployed, not host-qualified, and not authorized for a formal run. This revision preserves the 65,536-byte certificate ceiling and fixes v6's mismatch between that ceiling and the seven-chunk timing/capture budget.

Machine-readable plan: [v7 JSON](rdinp-v3b0-finalize-transfer-v3b2-preregistration-candidate-v7-20260924.json). The plan digest is inside the JSON and is cross-checked by `verify_rdinp_v3b2_canonical_runtime.py`.

## Trial plan and certificate-sized accounting

The matrix has five scenarios × three repetitions = 15 trials: `NO_LOSS`, `PROBE_RESPONSE_B2`, `FINALIZE_GLOBAL_B2`, `COMPOSED_B2`, and `ABORT_B2`. Expected terminals remain 12 `COMMITTED` and 3 `ABORTED`; probe traffic remains 375 unique sequences.

Let `C = ceil(certificatePayloadBytes / 384)`, taken only from the accepted, identity-bound `B0_FINALIZE_COMMIT_ACK`, where `1 <= C <= 171`. The COMMIT_ACK binds the payload size and SHA-256. These exact formulas are preregistered; runtime counts are not selected after seeing performance:

- Successful transfer datagrams: `162 + 6*C` (1..171 chunks; maximum 1,188).
- Successful request datagrams per direction: `81 + 3*C` (maximum 594).
- Successful logical operations: `27 + C` (maximum 198).
- Successful no-finalize-fault capture records: `2 * (81 + 3*C)`.
- Successful `ALL_FINALIZE_LOGICAL_MESSAGES` B=2 capture records: `108 + 4*C`.
- `ABORT_B2` capture records: 10.
- Matrix aggregate PCAP record count is computed by summing the per-trial formula bound to each COMMIT_ACK chunk count; the registered bound is 2,472..12,672, not the v6 fixed value 2,832.

Exact relay, wire-byte, and capture counters are derived from those same per-trial chunk counts. Each successful transfer is capped at 65,536 certificate bytes and at 171 chunks. Maximum successful application-layer bytes are 285,975 request + 548,169 response = 834,144 bytes.

## Loss and phase execution

Each logical request and ACK has three contiguous same-semantics copies. `copyOrdinal` is excluded from the semantic digest. The conditional loss claim is only for a registered per-direction study-flow datagram stream with maximum loss burst `B=2`; each contiguous 3-copy group then contains at least one delivered copy. This is not a general UDP reliability claim.

`SAMPLE_BATCH` sends sample indices 1..25 in order, keeping each operation's copies contiguous, and gathers unique ACKs under one absolute phase deadline. `CERTIFICATE_GET` sends all `C` chunk groups in ascending index order and gathers unique chunks under one absolute phase deadline. These phases are batched/pipelined, not per-item stop-and-wait.

Phase deadlines: BEGIN 800 ms; SAMPLE_BATCH 800 ms; COMMIT 800 ms; CERTIFICATE_GET 1,000 ms. With the still-unverified assumptions of one-way delay <=100 ms in each direction, server batch WCET <=100 ms, client dispatch/validation/ledger WCET <=100 ms, uplink >=25 Mbit/s, downlink >=10 Mbit/s and the current maximum wire vectors, the `C=171` GET bound is 906.4336 ms, leaving 93.5664 ms in that phase. This is a conditional model, not a measured guarantee or WCET proof.

Normal phase budget is 3,400 ms; the bounded abort reserve is 800 ms; a 5,000 ms fixed transfer lease leaves 800 ms slack. Per-trial work/terminal limits remain 18.2/19.0 s; matrix/session limits remain 300/360 s.

## Acceptance boundary

Before freezing, verify the Windows and server JSON runtimes, exact certificate-size/chunk formulas, pipelining, response allowlist, `B=2` fault placement, PMTU >=1,048 bytes, endpoint throughput/WCET and path delay. Expected PCAP counts must be recomputed from each accepted COMMIT_ACK's bounded `C`; captures must still match exact per-trial identities and formulas, contain no IPv4 fragments or truncation, and report `captured=received` and zero kernel drops.

The v7 candidate does not establish clock accuracy, hard real-time behavior, 6G bearer guarantees, kernel loss qualification, or a final 6G intention-negotiation protocol. Any gate failure stops the single registered attempt; no automatic retry. A fix requires a new version and preregistration.
