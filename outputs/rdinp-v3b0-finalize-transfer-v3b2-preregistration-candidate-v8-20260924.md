# RDINP V3-B0 finalize-transfer v3b2 qualification preregistration candidate v8

Status: unfrozen local candidate; not deployed, not host-qualified, and not authorized for a formal run. This revision preserves the 65,536-byte certificate ceiling and repairs both the 171-chunk budget mismatch and a v7 probe-counter undercount.

Machine-readable plan: [v8 JSON](rdinp-v3b0-finalize-transfer-v3b2-preregistration-candidate-v8-20260924.json). Its canonical plan digest is bound to the schema and wire-vector ledger and checked by `verify_rdinp_v3b2_canonical_runtime.py`.

## Trial plan and attempt-count aggregation

The matrix has five scenarios × three repetitions = 15 trials: `NO_LOSS`, `PROBE_RESPONSE_B2`, `FINALIZE_GLOBAL_B2`, `COMPOSED_B2`, and `ABORT_B2`. It expects 12 `COMMITTED` and 3 `ABORTED` terminal states and 375 unique probe sequences.

Probe packet totals are sums over each trial's preregistered attempt vectors—not an inference from response-loss scenarios:

- client probe sends/request ingress: 405;
- probe request drops: 18; forwarded/server receives: 387;
- server probe responses/response ingress: 387;
- probe response drops: 12; forwarded/client receives: 375.

This accounts for `COMPOSED_B2` sending 33 requests in each of its three repetitions: six requests are dropped, and two further sends follow the registered response-loss attempts. v7 undercounted these 18 request datagrams; v8 derives every aggregate from trial rows.

## Certificate-sized transfer and capture accounting

For each committed trial, `C = ceil(certificatePayloadBytes / 384)`, taken only from the accepted COMMIT_ACK bound to the transfer identity and certificate SHA-256; `1 <= C <= 171`. These exact per-trial formulas are preregistered:

- successful logical operations: `27 + C`;
- request datagrams and ACK datagrams per direction: `81 + 3*C`;
- total successful transfer datagrams: `162 + 6*C` (maximum 1,188);
- successful no-finalize-fault capture records: `2 * (81 + 3*C)`;
- successful `ALL_FINALIZE_LOGICAL_MESSAGES` B=2 capture records: `108 + 4*C`;
- `ABORT_B2`: 12 request/ACK datagrams, 10 external capture records.

The exact matrix PCAP count is the sum of these per-trial formulas plus the fixed probe capture count; it is not a fixed post-hoc number. The preregistered aggregate range is **2,490–12,690** records. At `C=7` in every committed trial, the corresponding count is 2,850. For all outcomes, each trial's expected count is recomputed from its accepted COMMIT_ACK and compared with the relay counters and full PCAP identity multiset.

Certificate maximum is 65,536 bytes; raw chunk size is 384 bytes. Maximum successful application bytes are 285,975 request + 548,169 response = 834,144 bytes.

## Loss, batching and deadlines

Each logical request and ACK has three contiguous, same-semantics copies. The conditional loss claim applies only to a registered per-direction study-flow datagram stream with maximum burst `B=2`; it is not a general UDP reliability claim.

`SAMPLE_BATCH` sends indices 1..25 in order, with each operation's three copies contiguous, and collects unique ACKs within one fixed absolute deadline. `CERTIFICATE_GET` similarly emits all `C` chunk groups in ascending index order and collects unique chunks in one fixed phase. Both are bounded pipeline batches, not per-item stop-and-wait.

Phase limits are BEGIN 800 ms, SAMPLE_BATCH 800 ms, COMMIT 800 ms, CERTIFICATE_GET 1,000 ms. Under the still-unverified assumptions of one-way delay <=100 ms each direction, server batch WCET <=100 ms, client dispatch/validation/ledger WCET <=100 ms, uplink >=25 Mbit/s, downlink >=10 Mbit/s, and current maximum wire vectors, the 171-chunk GET bound is 906.4336 ms (93.5664 ms conditional margin). This is a model, not a measured guarantee or WCET proof.

Normal phase allowance is 3,400 ms; bounded abort reserve is 800 ms; the fixed 5,000 ms transfer lease leaves 800 ms slack. Work/terminal deadlines remain 18.2/19.0 s; matrix/session deadlines remain 300/360 s.

## Acceptance boundary

Before freezing, verify Linux and Windows runtime vectors, response allowlisting, pipeline semantics, `B=2` fault placement, PMTU >=1,048 bytes, delay, endpoint WCET and direction throughput. Captures must have no IPv4 fragments or truncation, match every per-trial formula and identity, and show `captured=received` with zero kernel drops. A gate failure stops the single registered attempt; no automatic retry.

The candidate does not establish clock accuracy, hard real-time behavior, 6G bearer guarantees, kernel-loss qualification, or a final 6G intention-negotiation protocol. Formal execution remains unauthorized until a separately implemented and frozen package is reviewed and both hosts are coordinated.
