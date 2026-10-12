# V3-B0 finalize-transfer v3b2 datagram adapter review note

Status: local, socketless implementation candidate; not frozen, not host-integrated, and not authorized for a formal matrix.

## Purpose and boundary

`rdinp_v3b2_datagram_endpoint.py` is a narrow adapter between received UDP payload bytes and the pure `TransferLedger` reference state machine. It does not create sockets, schedule timers, compare clocks from different hosts, send packets, configure a relay, or claim a worst-case execution time. A future runner may call it from a single-threaded receive loop and send each returned ACK group contiguously, but that integration has not been implemented or measured.

The adapter is intended to make the wire boundary explicit: a datagram is either rejected without a ledger transition, suppressed as a duplicate physical copy, or dispatched once and answered with one three-datagram ACK group.

## Input contract

- Input is bytes or bytearray with a maximum payload of 1,000 bytes.
- Payload must decode as UTF-8 JSON, have an object root, and equal the canonical JSON encoding of the parsed object byte-for-byte. This rejects whitespace/ordering variations and duplicate-key encodings that do not survive canonical round-trip.
- Only the five registered request types are dispatchable: `B0_FINALIZE_BEGIN`, `B0_FINALIZE_SAMPLE`, `B0_FINALIZE_COMMIT`, `B0_CERTIFICATE_GET`, and `B0_FINALIZE_ABORT`. Response types and unknown message types are dropped.
- Closed field sets, protocol/version identity, bounded identifiers, digest formats, sample indexes/sequences, attempt ranges, nanosecond-string formats, and certificate chunk index are checked before ledger dispatch. The full Draft 2020-12 schema is loaded and its own schema is checked at endpoint construction; hot-path request decisions use a narrow exact-shape validator.
- `copyOrdinal` must be an integer in the registered 1..3 range. A mathematically integral JSON float is accepted consistently with the Draft 2020-12 integer type semantics, but booleans are not integers.

## Copy, deduplication, and response contract

The semantic deduplication digest covers the canonical request object with only `copyOrdinal` removed. Consequently, the first valid copy received for a logical request dispatches once; later copies with the same semantic content but different copy ordinals are suppressed. The digest is retained only after successful ledger dispatch and response encoding.

One accepted logical request returns exactly three canonical response payloads, with response copy ordinals 1, 2, and 3. Each response records the ordinal of the first request copy that caused dispatch. A suppressed duplicate returns no payloads. Invalid, oversized, noncanonical, wrong-direction, schema-invalid, or over-capacity requests return a fail-closed status without dispatch.

The dedup cache is bounded at 4,000 semantic request digests. The current preregistered profile estimates at most 2,985 request datagrams across its complete host inventory. At capacity the adapter drops new requests rather than evicting entries and risking duplicate state transitions. The cache is process-local; restart/recovery durability is not provided by this adapter and remains an integration requirement if the experiment profile is extended across process restarts.

## Timing and resource boundary

`process_datagram(datagram, now_ns)` receives a caller-supplied local monotonic integer and passes it to the reference ledger. The adapter neither obtains time itself nor compares client and server monotonic clocks. Absolute phase deadlines, receive-loop fairness, contiguous ACK transmission, retransmission scheduling, and abort timing belong to a future host runner.

An optimized local microbenchmark processed 25 unique sample requests in approximately 13.2 ms total on the local Python 3.13.9 environment (mean about 0.53 ms/request in that run). This is a development measurement only—not a WCET bound, Linux-server result, throughput guarantee, or admission-control proof. The preregistered server-batch WCET assumption still requires target-host measurement and a conservative margin.

If response encoding unexpectedly exceeds the 1,000-byte limit after the ledger has transitioned, the adapter raises an implementation error. The caller must fail the host run closed; it must not retry that operation as though no state change occurred.

## Test evidence

The v4 review bundle's six unittest modules contain 59 tests and pass on the local Python 3.13.9 environment with `jsonschema` 4.25.0. The added endpoint tests cover a complete socketless transfer, chunk reassembly, triplicate ACKs, duplicate-copy suppression, out-of-order first arrival, malformed and oversized payload rejection, invalid direction, bounded-cache exhaustion, and differential comparison of the fast validator with the full JSON Schema over explicit cases and more than 400 boundary mutations.

The canonical wire/plan verifier separately reports `valid: true` on local Python 3.11.0, 3.13.9, and 3.14.4 with identical schema, plan, and wire-ledger digests. The local Python 3.11 and 3.14 environments do not have `jsonschema`, so the full six-module suite has not been claimed on those runtimes.

## Remaining gates

1. Run the canonical verifier and all six unittest modules on the server's Python 3.12.4 as the ordinary user; stop if the required `jsonschema` package is missing. Do not install packages as part of this review.
2. Run the separately supplied synthetic fragment-filter check against the server's installed tcpdump/libpcap and the proposed fragment-inclusive BPF filter. This is a read-only tool check, not an experiment.
3. Implement and review actual Windows client/Linux server runners, including explicit socket deadlines, process lifecycle, capture PID/argv evidence, response-group transmission, fail-closed behavior, and bounded cache ownership.
4. Measure target-host processing time and effective PMTU; establish whether the 1,000-byte application payload ceiling safely fits the path. Verify relay fault scope and packet/counter semantics.
5. Only after those gates pass, freeze the preregistration and separately coordinate/authorize a formal cross-host matrix.

No server-side run, host qualification, formal matrix, deployment, or evidence collection is represented by this note.
