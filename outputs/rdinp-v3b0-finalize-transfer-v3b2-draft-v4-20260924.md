# RDINP V3-B0 finalize-transfer v3b2 — candidate protocol draft v3

Status: offline candidate only; not frozen, deployed, cross-host qualified, or authorized for formal execution. This protocol bounds transfer and terminalization of V3-B0 clock-qualification output. It does not prove clock correctness or constitute the final 6G intention-negotiation protocol.

## 1. Fault model and duplicate semantics

The loss guarantee is conditional on a maximum run of `B=2` consecutive losses in each registered direction-specific study-flow datagram stream. Every logical request and ACK is sent in three contiguous copies (`copyOrdinal=1,2,3`). Under that exact model, no three-copy group can be entirely lost. This is not generic UDP reliability and does not bound delay.

The semantic digest excludes `copyOrdinal` and includes protocol version, run/trial/probe/transfer identities and all business fields. One planned triplicate send group is one logical request. The first schema-valid copy from that group received by the server is dispatched once and emits one contiguous three-datagram ACK group. Subsequent physical copies with the same semantic digest are suppressed and emit no additional ACK group. The response's `causedByRequestCopyOrdinal` records which request copy first reached the server. A client completes on one valid identity-matching ACK copy; it does not wait for all three. A later application-level resend group for the same finalize-transfer operation is not permitted in this profile. The reference ledger can return stable outcomes for a direct idempotent replay, but the UDP adapter does not retransmit a cached ACK group. Business-key collisions (for example, a reused sample index with different content) reject without overwriting accepted state. A nonce collision under another `transferId` rejects the new BEGIN without poisoning the original transfer. Arrival may reorder; samples/chunks are correlated by explicit indices.

## 2. Closed wire interface

The closed JSON Schema is [v3b2 Schema](rdinp-v3b0-finalize-transfer-v3b2.schema.json); maximum canonical vectors are in the [wire-vector ledger](rdinp-v3b0-finalize-transfer-v3b2-wire-vectors-v1-20260924.json). The ten message types are five request/response pairs:

| Request | Response | Contract |
|---|---|---|
| `B0_FINALIZE_BEGIN` | `B0_FINALIZE_BEGIN_ACK` | Bind nonce, boot identity, transfer identity, 25-sample contract and transcript digest. |
| `B0_FINALIZE_SAMPLE` | `B0_FINALIZE_SAMPLE_ACK` | Submit one indexed sample; exact replay is idempotent. |
| `B0_FINALIZE_COMMIT` | `B0_FINALIZE_COMMIT_ACK` | Commit only with all samples, matching digest and passing semantic oracle. |
| `B0_CERTIFICATE_GET` | `B0_CERTIFICATE_CHUNK` | Retrieve indexed certificate chunks and verify complete reassembly. |
| `B0_FINALIZE_ABORT` | `B0_FINALIZE_ABORT_ACK` | Attempt bounded terminalization; never misreport committed state as aborted. |

Identity strings are ASCII `[A-Za-z0-9._:-]` with `studyRunId<=40`, `trialId<=32`, `probeId<=32`; `transferId` is a persistent random 128-bit value. Every wire object is closed (`additionalProperties=false`). Canonical UTF-8 JSON uses sorted keys and compact separators. A pre-send gate rejects any datagram above 1,000 bytes; IP fragmentation is forbidden. Successful `certificateId` is deterministically `sha256:` plus lowercase `certificateSha256`.

Certificates are at most 65,536 bytes. Raw chunk size is 384 bytes, so `C=ceil(payloadBytes/384)` and `1<=C<=171`. A successful chunk includes digest, index/count and base64 bytes; an error chunk includes bound digest/index/error only. Internal orchestration fields are excluded by an explicit response allowlist before schema validation.

## 3. State machine and terminal outcomes

```text
NONE --valid BEGIN--> OPEN
OPEN --new or identical SAMPLE--> OPEN
OPEN --valid COMMIT, complete set and oracle pass--> COMMITTED
OPEN --client ABORT--> ABORTED
OPEN --same-transfer semantic collision--> REJECTED
OPEN --fixed server-local lease expiry--> EXPIRED
COMMITTED --ledger-level duplicate COMMIT--> COMMITTED (same logical outcome; identical UDP copy suppressed at adapter)
COMMITTED --valid GET for another chunk index--> COMMITTED (requested chunk outcome)
COMMITTED --ABORT--> COMMITTED_TOO_LATE (never claim ABORTED)
ABORTED/REJECTED/EXPIRED --ledger-level replay--> same terminal outcome; identical physical UDP copies are suppressed at adapter
```

At most 15 transfers are retained per host session, with only one OPEN at a time. Lease is fixed at 5 s from first accepted BEGIN and is not extended by replay; server session timeout is 360 s. Retention is capped at 25 samples and 65,536 certificate bytes per transfer. Incomplete/conflicting COMMIT never issues a certificate. Client distinguishes `ABORTED` from `ABORT_UNCONFIRMED`; without an identity-bound ACK or authoritative terminal record, agreement is not claimed. Process restart/boot-ID change is outside the UDP lemma and fails the attempt closed.

## 4. Retried phases, deadlines and resource bounds

BEGIN has one logical pair, SAMPLE_BATCH 25 pairs, COMMIT one pair, and CERTIFICATE_GET `C` pairs. Sample groups are emitted in index order; certificate groups are emitted in chunk order after COMMIT_ACK. Both multi-operation phases are bounded pipeline batches under one immutable absolute phase deadline—not per-item stop-and-wait. A stop-and-wait implementation does not satisfy this timing model.

Deadlines: BEGIN 800 ms; SAMPLE_BATCH 800 ms; COMMIT 800 ms; CERTIFICATE_GET 1,000 ms. Under assumptions of one-way delay <=100 ms each direction, server batch WCET <=100 ms, client dispatch/validation/ledger WCET <=100 ms, uplink >=25 Mbit/s and downlink >=10 Mbit/s, a 171-chunk GET batch is bounded by 906.4336 ms. The remaining 93.5664 ms is conditional model margin, not measurement or WCET proof. Effective PMTU must be >=1,048 bytes for the 1,000-byte UDP payload plus the conservative 48-byte IP/UDP accounting overhead; packet capture must verify zero fragmentation.

Normal phase budget is 3.4 s plus an 0.8 s abort reserve within the fixed 5 s lease, leaving 0.8 s lease slack. Trial work/terminal limits are 18.2/19.0 s. A 15-trial matrix uses a 300 s deadline within a 360 s server session.

For committed trial `i`, let `C_i=ceil(certificatePayloadBytes/384)` from the accepted identity-bound COMMIT_ACK. Exact counts are:

- logical operations: `27+C_i`;
- request datagrams and ACK datagrams per direction: `81+3*C_i`;
- transfer datagrams total: `162+6*C_i`;
- external capture records with no transfer loss: `2*(81+3*C_i)`;
- external capture records under `ALL_FINALIZE_LOGICAL_MESSAGES` B=2: `108+4*C_i`.

An `ABORT_B2` trial has two logical operations, 12 request/ACK datagrams total, and 10 external capture records. The 15-trial matrix has 12 committed and 3 aborted trials. Exact aggregate PCAP is computed as a sum of the preregistered per-trial formulas plus probe traffic, using each accepted COMMIT_ACK chunk count; it is a formula, not a fixed post-hoc count. For v3b2 v8, probe attempt vectors sum to 405 client requests (18 dropped, 387 forwarded), 387 server responses (12 dropped, 375 forwarded). Total aggregate PCAP is bounded by 2,490..12,690 records; when all committed trials have C=7 it is 2,850.

## 5. Claim limits and gates before freeze

This profile does not claim UTC accuracy, hard real-time behavior, generic UDP reliability, 6G bearer guarantees, or kernel-loss qualification. It is an application-level bounded transfer/terminalization candidate around the existing clock-probe retry qualification.

Before freezing a host package: (1) run canonical vectors and plan checks on actual Linux/Windows JSON runtimes; (2) test reordering, duplicate copies, cross-group bursts, nonce replay, same-key/different-content, missing samples, digest conflicts, chunk loss/duplication/reordering, and ABORT/COMMIT races; (3) measure PMTU, path delay, endpoint batch WCET, throughput and `B=2` fault/capture placement; (4) bind exact source/build/schema/plan hashes and fresh output-directory gates. Any unmet assumption requires a revised profile and recomputed budgets before freezing. A formal attempt is single-shot: on any invalid or uninterpretable evidence, stop and preserve it; no automatic retry.
