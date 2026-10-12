# RDINP V3-B0 finalize-transfer v3b2 — candidate protocol draft v2

Status: offline candidate only. Not frozen, deployed, cross-host qualified, or authorized for a formal run. This draft defines bounded transfer and terminalization of V3-B0 qualification output; it does not prove clock correctness or constitute the final 6G intention-negotiation protocol.

## 1. Conditional fault model and copy rule

The only loss guarantee considered here is a maximum run of `B=2` consecutive losses in each registered direction-specific study-flow datagram stream. Each logical operation is sent as three contiguous copies (`copyOrdinal=1,2,3`). Since no length-three group can be entirely lost under that model, at least one copy is delivered. This conclusion requires the groups to remain contiguous at the actual injection/capture point; it does not imply generic UDP reliability or bound delay.

The semantic digest excludes `copyOrdinal` but includes version, run/trial/probe/transfer identity and business fields. Identical replay is idempotent; the first accepted request mutates state once and emits one contiguous three-copy ACK group. Same-key/different-content replay rejects without overwriting accepted data. A nonce collision under another transfer ID rejects the new BEGIN without poisoning the original transfer. Arrival may be reordered; samples and chunks are correlated by their explicit indices.

## 2. Wire interface

The closed JSON Schema is [v3b2 Schema](rdinp-v3b0-finalize-transfer-v3b2.schema.json), and the canonical length/digest ledger is [wire vectors](rdinp-v3b0-finalize-transfer-v3b2-wire-vectors-v1-20260924.json). Ten message types form five request/response pairs:

| Request | Response | Purpose |
|---|---|---|
| `B0_FINALIZE_BEGIN` | `B0_FINALIZE_BEGIN_ACK` | Bind transfer identity, nonce, boot identity, 25-sample contract and transcript digest. |
| `B0_FINALIZE_SAMPLE` | `B0_FINALIZE_SAMPLE_ACK` | Submit one indexed sample; identical replay is idempotent. |
| `B0_FINALIZE_COMMIT` | `B0_FINALIZE_COMMIT_ACK` | Verify complete sample set, transcript and semantic oracle; only then issue a candidate certificate. |
| `B0_CERTIFICATE_GET` | `B0_CERTIFICATE_CHUNK` | Retrieve an indexed certificate chunk and verify complete reassembly. |
| `B0_FINALIZE_ABORT` | `B0_FINALIZE_ABORT_ACK` | Attempt bounded terminalization; a committed transfer is never misreported as aborted. |

Identity fields use ASCII `[A-Za-z0-9._:-]` with `studyRunId<=40`, `trialId<=32`, `probeId<=32`; `transferId` is a persistent random 128-bit identifier. Wire objects are closed (`additionalProperties=false`). Canonical UTF-8 JSON is sorted-key/compact encoding; a local pre-send size gate rejects any datagram over 1,000 bytes. No IP fragmentation is permitted. A successful COMMIT_ACK sets `certificateId = "sha256:" + lowercase(certificateSha256)`.

Certificate payload is at most 65,536 bytes and is divided into 384-byte raw chunks, giving `C=ceil(payloadBytes/384)` in `1..171`. A successful chunk carries the certificate digest, chunk index/count and base64 bytes; a rejected chunk carries the identity-bound digest/index and an error code, never a partial success body. The response encoder uses an explicit allowlist so internal state fields do not leak onto the wire.

## 3. State and termination

```text
NONE --valid BEGIN--> OPEN
OPEN --new or identical SAMPLE--> OPEN
OPEN --valid COMMIT, all samples and oracle pass--> COMMITTED
OPEN --client ABORT--> ABORTED
OPEN --same-transfer semantic collision--> REJECTED
OPEN --fixed local lease expires--> EXPIRED
COMMITTED --duplicate COMMIT/GET--> COMMITTED (same cached certificate/chunk)
COMMITTED --ABORT--> COMMITTED_TOO_LATE (never claim ABORTED)
ABORTED/REJECTED/EXPIRED --replay--> same terminal result
```

One host session retains at most 15 transfers and at most one OPEN transfer. A transfer lease is fixed at 5 s from first accepted BEGIN and is not renewed by replay; session timeout is 360 s. At most 25 samples and 65,536 certificate bytes are retained per transfer. Conflicting or incomplete COMMIT does not issue a certificate. After failure, client outcomes distinguish `ABORTED` from `ABORT_UNCONFIRMED`; without an identity-bound ACK/authoritative terminal record, the client must not claim agreement. Host restart/boot-ID change is outside the UDP-loss lemma and fails the attempt closed.

## 4. Deadlines and resource model (conditional)

The four fixed phases are BEGIN (1 pair), SAMPLE_BATCH (25 pairs), COMMIT (1 pair), and CERTIFICATE_GET (`C` pairs). SAMPLE_BATCH emits all sample groups in index order; CERTIFICATE_GET emits all chunk groups in index order after COMMIT_ACK. Each phase uses one non-extendable absolute deadline. Both multi-operation phases are bounded pipelined batches, not per-operation stop-and-wait; the deadline model is invalid if an implementation waits one RTT per sample or chunk.

Phase limits are 800/800/800/1,000 ms. For the maximum 171-chunk GET batch, maximum wire payloads 417/1,000 bytes, 48 bytes IP/UDP overhead, one-way delay <=100 ms each direction, server batch WCET <=100 ms, client work WCET <=100 ms, uplink >=25 Mbit/s and downlink >=10 Mbit/s, the conditional GET bound is 906.4336 ms. The remaining 93.5664 ms is model margin, not a measured guarantee. All path, endpoint, rate and PMTU assumptions remain to be measured or rejected.

Normal phase allowance is 3.4 s, plus an 0.8 s abort reserve, within the 5 s fixed transfer lease (0.8 s lease slack). Trial work/terminal deadlines are 18.2/19 s. A 15-trial matrix has a 300 s deadline inside a 360 s server session. Maximum successful transfer is 1,188 attempted datagrams and 834,144 application bytes; actual transfer counts are derived from `C` as defined below.

For a committed trial with `C` chunks, pre-registered exact formulas are:

- logical operations: `27 + C`;
- request copies and ACK copies, each direction: `81 + 3*C`;
- total transfer datagrams: `162 + 6*C`;
- no-finalize-fault external capture records: `2*(81 + 3*C)`;
- `ALL_FINALIZE_LOGICAL_MESSAGES` B=2 external capture records: `108 + 4*C`.

For the two-operation `ABORT_B2` case, the transfer has 12 request/ACK datagrams and 10 external capture records. The fixed matrix has 15 trials (12 commits, 3 aborts); expected aggregate capture is computed by summing those pre-registered per-trial formulas using each accepted, transfer-bound COMMIT_ACK's `certificatePayloadBytes` and `certificateSha256`. The allowed aggregate is 2,472..12,672 records. The committed ACK is not a performance-selected outcome; it determines the exact transfer length the protocol must complete. The validator must recompute each trial's expected counts from the ACK and compare the full capture/relay identity multiset.

## 5. Claim boundaries and pre-freeze gates

This profile does not claim UTC accuracy, hard real-time guarantees, generic UDP reliability, wireless/6G bearer behavior, or kernel-loss qualification. It is an application-level bounded transfer/terminalization candidate around the existing clock-probe retry qualification.

Before freezing a host package:

1. Run schema/vector/plan checks on the actual Linux and Windows Python runtimes; compare all 10 canonical vectors and digests.
2. Test reordering, duplicate copies, cross-group boundaries, nonce replay, same-key/different-content, missing samples, digest mismatch, chunk loss/duplication/reordering and ABORT/COMMIT races.
3. Verify the 1,000-byte send gate and effective PMTU >=1,048 bytes; measure path delay, endpoint batch WCET and direction throughput. If assumptions fail, revise the profile and recompute before freezing.
4. Bind runner builds, plan/schema/vector hashes, attempt ordinal and empty output-directory gate. Coordinate both hosts and perform at most one registered run; on any invalid or uninterpretable evidence, stop and preserve it. No automatic retry.

The v7 preregistration remains a candidate. It is not itself a runner package; formal execution requires a separately implemented, tested, frozen package and explicit host coordination.
