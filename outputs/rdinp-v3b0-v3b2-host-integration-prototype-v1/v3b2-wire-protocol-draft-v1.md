# RDINP V3-B0 / v3b2 finalize-transfer interface — draft v1

Status: local design draft derived from the disposable host-integration prototype. It is not frozen, deployed, cross-host qualified, or authorized for a formal run. This is a bounded certificate-transfer subprotocol for the V3-B0 clock experiment, not the final 6G intention-negotiation protocol.

## 1. Design objective and claim boundary

The V2 attempt-3 evidence shows a message-framing failure: the client sent 14,405–14,425-byte finalize requests and the server returned 2,940–2,970-byte acknowledgements. At a 1,500-byte IPv4 MTU these datagrams fragmented. The capture selected UDP port 46071, which did not retain non-initial fragments; the strict evidence decoder then rejected the first fragment. tcpdump's 204/204/0 counters did not establish datagram completeness.

This candidate replaces those large single datagrams with a closed, indexed transfer. Its intended properties are:

1. Every actual serialized UDP application payload is at most 1,000 UTF-8 bytes; the sender checks before send and the receiver checks before JSON parsing.
2. A 25-sample transcript is bound by a canonical SHA-256 digest and transferred as individually indexed samples.
3. Candidate bytes are retrieved as indexed, bounded chunks and reassembled only after identity, size, canonical-JSON, semantic, and digest checks.
4. One bounded ABORT path and explicit terminal outcomes prevent the client from claiming an abort when the server may already have committed.
5. The loss statement is conditional: with three contiguous copies and at most two consecutive losses in each registered direction-specific study-flow stream, each logical request group and acknowledgement group has at least one delivered datagram.

These properties do not by themselves establish PMTU, target-host WCET, production reliability, UTC accuracy, hard real-time behavior, 6G bearer guarantees, or cryptographic authenticity. SHA-256 binds bytes; it does not authenticate a sender. The existing candidate checks the configured UDP peer at the client but does not add a message signature or MAC; the server does not persist the original challenge peer address either. It is not an authenticated hostile-network protocol. See the [trust-boundary code review](v3b2-trust-boundary-review-v1.md).

## 2. Envelope, identity, and encoding

Every request and response has a closed JSON object with these common fields:

| Field | Candidate constraint |
|---|---|
| protocol | exactly 6G-RDINP |
| version | exactly clock-implementation-qualification-v3b2 |
| type | one of the ten registered message types below |
| studyRunId | ASCII identifier, 1–40 characters |
| trialId | ASCII identifier, 1–32 characters |
| probeId | ASCII identifier, 1–73 characters; host construction is studyRunId + colon + trialId |
| transferId | fresh 128-bit value encoded as 32 lowercase hexadecimal characters |
| copyOrdinal | integer 1–3 |
| causedByRequestCopyOrdinal | response-only integer 1–3 identifying the first accepted request copy |

The allowed ASCII identifier alphabet is A–Z, a–z, 0–9, period, underscore, colon, and hyphen. Each message has no undeclared fields. Timestamp-like nanosecond values are decimal strings, not JSON numbers, to avoid cross-runtime integer precision loss.

Canonicalization is UTF-8 JSON, sorted string object keys, compact separators, non-ASCII characters emitted as UTF-8, and non-finite numbers forbidden. The v3b2 wire profile additionally forbids all floating-point values (not merely NaN/Infinity); protocol numeric fields must be integer tokens, and nanosecond timestamps remain decimal strings. This avoids cross-runtime ambiguity between encodings such as `1` and `1.0`. JSON Schema checks the parsed semantic object; the canonical wire gate is intentionally stricter about numeric lexical form and rejects any parsed float before request state can change. The exact canonical bytes—not an estimate—are measured before send. Payloads above 1,000 bytes fail closed. The receive path rejects an oversized datagram before JSON decoding.

## 3. Message types and operation contracts

All responses echo the full protocol/version/run/trial/probe/transfer identity and add copyOrdinal plus causedByRequestCopyOrdinal. Response copies for one accepted logical request are byte-identical except for response copyOrdinal.

| Request → response | Request-specific fields | Response-specific result |
|---|---|---|
| B0_FINALIZE_BEGIN → B0_FINALIZE_BEGIN_ACK | challengeNonce, clientBootId, expectedSampleCount=25, sampleTranscriptSha256, issuedClientWallNs, issuedClientMonotonicNs | accepted, reasonCode, expectedSampleCount=25 |
| B0_FINALIZE_SAMPLE → B0_FINALIZE_SAMPLE_ACK | sampleIndex 1–25, one sample object | accepted, reasonCode, sampleIndex |
| B0_FINALIZE_COMMIT → B0_FINALIZE_COMMIT_ACK | expectedSampleCount=25, sampleTranscriptSha256 | accepted, reasonCode, missingSampleIndexes; on success certificateId, certificateSha256, certificatePayloadBytes, certificateChunkBytes=351, certificateChunkCount 1–187 |
| B0_CERTIFICATE_GET → B0_CERTIFICATE_CHUNK | certificateSha256, chunkIndex 0–186 | either certificateSha256, chunkIndex, chunkCount, chunkDataBase64, or a bounded errorCode |
| B0_FINALIZE_ABORT → B0_FINALIZE_ABORT_ACK | failedPhase, reasonCode, failureDigest | accepted, reasonCode, terminalState, stateDigest |

A sample object is closed and contains exactly: sequence, attempt, clientSendWallNs, clientSendMonotonicNs, serverReceiveWallNs, serverReceiveMonotonicNs, serverSendWallNs, serverSendMonotonicNs, clientReceiveWallNs, clientReceiveMonotonicNs, requestPayloadSha256, and responsePayloadSha256. sequence is 1–25; attempt is 1–9; each time is a decimal string of 1–20 digits; each digest is 64 lowercase hexadecimal characters. The enclosing sampleIndex must equal sample.sequence.

BEGIN rejection reasons are TRANSFER_COLLISION, NONCE_REPLAY_OR_COLLISION, IDENTITY_MISMATCH, and RESOURCE_LIMIT. SAMPLE rejection reasons are TRANSFER_NOT_OPEN, SAMPLE_COLLISION, SAMPLE_SEMANTIC_REJECTED, and IDENTITY_MISMATCH. COMMIT rejection reasons are MISSING_SAMPLES, TRANSCRIPT_MISMATCH, SAMPLE_SEMANTIC_REJECTED, IDENTITY_MISMATCH, TRANSFER_NOT_OPEN, COMMIT_COLLISION, and CERTIFICATE_SIZE_INVALID. A successful COMMIT uses CANDIDATE_READY and binds the certificate digest, exact byte length, chunk size, and chunk count.

The successful COMMIT_ACK certificateId is sha256: followed by the lowercase certificate SHA-256. Certificate-chunk errorCode is one of TRANSFER_NOT_OPEN, IDENTITY_MISMATCH, or CHUNK_INDEX_INVALID. The ABORT failedPhase enum is BEGIN, SAMPLE_BATCH, COMMIT, CERTIFICATE_GET, LOCAL_VALIDATION, or LOCAL_DEADLINE. The request reason enum is PHASE_DEADLINE, INVALID_RESPONSE, IDENTITY_MISMATCH, DIGEST_MISMATCH, SIZE_LIMIT, SEMANTIC_REJECTED, or LOCAL_RESOURCE_ADMISSION_FAILED. failureDigest is SHA-256 over the canonical identity, phase, and reason material, excluding the digest field itself. ABORT_ACK reasonCode is ABORTED, IDENTICAL_REPLAY, COMMITTED_TOO_LATE, ALREADY_ABORTED, ALREADY_REJECTED, TRANSFER_EXPIRED, or UNKNOWN_TRANSFER; terminalState is ABORTED, COMMITTED, REJECTED, EXPIRED, or UNKNOWN and must match the reason.

The machine-readable closed JSON Schema is [rdinp-v3b0-finalize-transfer-v3b2.schema.json](rdinp-v3b0-finalize-transfer-v3b2.schema.json). The [maximum canonical wire-vector ledger candidate](v3b2-wire-vector-ledger-candidate-v1.json) covers the ten message types and listed outcome variants under the current maximum-identity profile; [its generator](build_v3b2_wire_vector_candidate.py) recomputes the schema-bound lengths and payload hashes. The maximum 997-byte full chunk uses the penultimate index (185), so it is semantically reachable for a 65,536-byte certificate; the final index (186) carries the 250-byte remainder. The ledger is an unfrozen local candidate, not a signed/frozen package artifact. This is the candidate endpoint schema in this prototype directory, not the older root-level 384-byte/171-chunk schema.

## 4. Copy, duplicate, and correlation semantics

One logical operation emits exactly one contiguous request-copy group with copyOrdinal 1, 2, 3. No second application-level send group is allowed for that operation. The semantic request digest excludes copyOrdinal and includes the operation identity and all business fields. The first schema-valid copy received by the server is applied once and causes one contiguous three-copy acknowledgement group. Later physical copies with the same semantic digest are suppressed and do not cause another acknowledgement group.

The client completes an operation on its first valid, identity-matching acknowledgement copy; it must not wait for all three copies. Late equivalent copies may be drained and recorded. Conflicting, malformed, unregistered, or wrong-peer responses fail closed. SAMPLE and certificate-chunk operations are correlated by explicit indexes, so network reordering is acceptable; duplicate same-index/same-content is idempotent, while a same-key/different-content sample is rejected without overwriting the earlier sample.

The finite-loss claim only follows when the three copies are contiguous in the registered directional packet stream and the B=2 loss bound applies to that stream. A simple proof is: if all three copies in a group were lost, that group itself would be a run of three consecutive losses, contradicting B=2. The local model also exhaustively checks 32,768 binary loss words across five consecutive groups (10,609 satisfy the global B=2 bound); each group in every allowed word contains a delivered copy. Apply independently to request and acknowledgement directions. This is not a generic UDP retry guarantee and does not bound queueing or endpoint execution time.

## 5. Transfer state and agreement outcomes

Server-side transfer states are OPEN, COMMITTED, ABORTED, REJECTED, and EXPIRED. UNKNOWN is an observation that the server has no matching transfer record; it is not a stored terminal state.

| Current state | Event | Result |
|---|---|---|
| absent | valid BEGIN | OPEN; bind transferId, trial identity, nonce, client boot identity, sample count, and transcript digest |
| OPEN | first valid sample index | store once; remain OPEN |
| OPEN | identical sample replay | acknowledge IDENTICAL_REPLAY; do not change state |
| OPEN | different content for an already used sample index or semantically invalid sample | REJECTED |
| OPEN | COMMIT with missing samples | reject with missing indexes; remain OPEN |
| OPEN | COMMIT with exact 25-sample transcript and semantic oracle pass | atomically issue one candidate and become COMMITTED |
| OPEN | COMMIT digest/oracle/size failure | REJECTED |
| OPEN | ABORT before lease expiry | ABORTED |
| OPEN | local server lease expires | EXPIRED |
| COMMITTED | exact same COMMIT at the reference-ledger layer | return the same committed result; do not issue a second candidate. The UDP adapter suppresses a semantic duplicate and emits no second ACK group. |
| COMMITTED | conflicting COMMIT | reject as COMMIT_COLLISION; preserve COMMITTED state |
| COMMITTED | GET matching digest and valid index before certificate retention expires | return requested chunk; remain COMMITTED |
| COMMITTED | ABORT | return COMMITTED_TOO_LATE / COMMITTED; never claim ABORTED |
| ABORTED, REJECTED, or EXPIRED | repeat operation | return the consistent terminal result or a bounded not-open result; never reopen |

A repeated identical BEGIN is idempotent within the current process. A nonce collision under another transferId rejects the new BEGIN without poisoning the original transfer. A conflicting request must never overwrite an existing transfer.

The client records commit outcomes separately: NOT_ATTEMPTED, ACKNOWLEDGED_NOT_ACCEPTED, ACKNOWLEDGED_COMMITTED, or OUTCOME_UNKNOWN. If COMMIT was sent but no conclusive response is received, the client must not infer rejection. An identity-bound ABORT acknowledgement reporting ABORTED confirms abort; COMMITTED_TOO_LATE confirms the opposite; absent or ambiguous terminal evidence remains unconfirmed and the trial fails closed.

The candidate bounds one OPEN transfer at a time, retains at most 15 transfers per host session, and caps the request-digest cache at 4,000 entries. These count/byte limits do not constitute a measured process-RSS or socket-queue memory bound; those remain target-resource checks. Current transfer state, nonce bindings, transfer contexts, and issuer state are in memory. The append-only evidence hash ledger is not a recovery log. A process restart invalidates the in-flight attempt; no same-attempt resume or crash-recovery guarantee is made. Preserve partial evidence and use only a separately preregistered fresh attempt.

## 6. Candidate size, resource, and time bounds

The current host-integration prototype uses:

- Maximum application payload: 1,000 bytes.
- Maximum candidate certificate: 65,536 bytes.
- Raw certificate chunk: 351 bytes; maximum chunk count is ceil(65,536 / 351) = 187.
- Maximum Base64 chunk text: 468 characters.
- Maximum tested full-identity chunk response: 997 bytes, leaving only 3 bytes below the application cap.
- Maximum sample count: 25.
- Per-transfer logical operations at the 187-chunk bound: 27 + 187 = 214 (BEGIN + 25 SAMPLE + COMMIT + GET).
- Maximum request copies and acknowledgement copies per committed transfer: 642 in each direction; 1,284 combined physical datagrams before any loss.
- Candidate phase ceilings: BEGIN 800 ms; SAMPLE_BATCH 800 ms; COMMIT 800 ms; CERTIFICATE_GET 1,000 ms; ABORT 800 ms.
- Candidate client transfer lease: 5,000 ms from the client-local monotonic start before BEGIN; every phase deadline is capped by this one absolute lease and the enclosing trial deadline. The server separately uses its own local monotonic receive time and fixed lease. Monotonic values are never compared across hosts.

For the 15-trial / 12-commit / 3-abort candidate matrix, a maximum-fill collector inventory is 12 × 214 + 3 × 2 = 2,574 planned logical operations, plus one post-reassembly ABORT reserve = 2,575. A server request-digest capacity of 4,000 exceeds 15 × (27 + 187 + 1) = 3,225. These are candidate arithmetic only; the matrix, collector lifetime, and error-path occupancy must be bound together in the new plan before freeze.

An updated conditional model using 187 chunks, a 458-byte maximum GET request, a 997-byte maximum chunk response, 48 bytes of IP/UDP overhead, one-way delay no greater than 100 ms in each direction, 100 ms server batch work, 100 ms client dispatch/validation work, uplink at least 25 Mbit/s, and downlink at least 10 Mbit/s yields a GET-phase bound of 959.83312 ms. The margin to the 1,000 ms candidate ceiling is 40.16688 ms. A one-input-at-a-time sensitivity calculation says this margin would be exhausted at about 120.083 ms one-way delay (with the other assumptions unchanged), at 17.335 Mbit/s uplink if only uplink varied, at 9.211 Mbit/s downlink if only downlink varied, or at 240.167 ms combined endpoint work. These are break-even arithmetic, not measured tolerances or a joint safe region; see the machine-checked sensitivity values in `v3b2-size-deadline-calculation-candidate-v1.json`. The nominal assumptions remain unverified—not target-host WCET or a deterministic runtime guarantee. The narrow margin is a freeze blocker until the assumptions are measured or the budget/profile is revised.

The path must support an effective PMTU of at least 1,048 bytes for a 1,000-byte UDP application payload plus the candidate's 40-byte IPv6 base header and 8-byte UDP header. Extension headers and tunnel encapsulation add overhead and must be included. A lower or unknown bidirectional effective PMTU fails closed.

## 7. Capture and evidence contract

The formal capture must retain the target UDP traffic and be able to observe non-initial IPv4 fragments. A port-only BPF filter is not sufficient. The old v8 plan proposes udp port 46071 or (ip[6:2] & 0x1fff != 0), which includes a separate non-initial-fragment clause; its exact target tcpdump/libpcap behavior must be verified against a fragment fixture before reuse. The new plan must explicitly state its IP-family boundary and keep it consistent with the parser and PMTU assumptions.

Qualification requires zero IP fragments, zero truncation, exact message identity/count reconciliation across client, server, relay, and PCAP, tcpdump captured=received=the recomputed expected count, and dropped-by-kernel=0. The parser must reject a fragmented packet; reassembly is not a waiver. A successful application exchange, client exit code zero, or tcpdump counters alone cannot create HOST-SUCCESS.

For a committed trial with C chunks, the logical-operation count is 27+C; each direction attempts 3(27+C) datagrams; combined attempted transfer datagrams are 6(27+C). For an abort-only BEGIN→ABORT trial, the candidate has 2 logical operations, 6 request-copy datagrams, and 6 acknowledgement-copy datagrams. Capture formulas depend on capture interface and relay placement and must be regenerated from the new preregistration, not copied from an older package.

## 8. Freeze blockers and source-version reconciliation

The older root-level v3b2 v8/v11 candidate uses probeId<=32, 384-byte chunks, 171 chunks, and hashes that bind that older schema. The disposable host-integration prototype changes probeId to 73 and chunks to 351/187. These branches are incompatible. The v8 plan, v11 manifest, prior wire-vector ledger, frozen v3b0 plan, and all failed evidence remain unchanged and must not be mixed with this draft.

Before a new package can be frozen, regenerate the schema, canonical vectors, reference ledger, deadline model, 15-trial plan, event/evidence schema, capture formulas, manifests, and source/build hashes from one selected version. The real Windows/Linux host runners still need the adapter integration and exact evidence hooks. Re-run the package suite on both target runtimes, verify actual send/receive size checks, PMTU and fragment-inclusive capture behavior, and obtain human review. No remote or formal run is authorized by this document.
