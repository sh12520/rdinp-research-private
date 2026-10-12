# V3-B0 v3b2 logical response collector review note

Status: socketless client-side component; not integrated into a Windows runner and not host-qualified.

`rdinp_v3b2_response_collector.py` implements the response half of the v3b2 transfer boundary. Create one `LogicalResponseCollector` per outstanding finalize-transfer logical request, send that request once as its planned contiguous copy ordinals 1, 2, and 3, then route received datagrams to the corresponding collector.

## Contract

- The hot path checks UTF-8 canonical JSON, a fast exact response-shape validator, the 1,000-byte payload cap, protocol/version and run/trial/probe/transfer identity, expected response type, and operation-specific identity (sample index, certificate digest/chunk index, or BEGIN sample count). The full Draft 2020-12 schema is checked at initialization and remains the differential-test oracle. The COMMIT ACK schema does not echo the request count/digest; the protocol therefore relies on exactly one COMMIT per transfer identity.
- Any one valid, identity-matching response copy with `copyOrdinal` 1..3 completes the logical operation. This is the exact guarantee supplied by the registered `B=2` burst-loss proof. It does not wait for all three physical ACK copies.
- Further copies with the same semantic response, ignoring only response `copyOrdinal`, are deduplicated. A valid but semantically conflicting copy sets a sticky conflict and makes the collector incomplete/invalid.
- The collector does not decide whether an observed ACK represents protocol acceptance or rejection; callers inspect the validated response's `accepted`, reason, chunk, or terminal-state fields.
- The collector owns no socket, monotonic clock, phase deadline, retry scheduler, batch orchestration, or abort logic. Those are runner responsibilities. If an operation is still unresolved at its absolute deadline, do not send a second application-level finalize-transfer request group; use the registered bounded abort/fail-closed path. The separate bounded clock-probe attempts remain unchanged.

## Verification

The offline tests cover one-copy completion, all seven legal three-copy response loss words under `B=2`, response-copy deduplication, semantic conflict detection, transfer and operation identity binding, malformed/noncanonical/oversized data, schema rejection, and differential agreement with the full schema over a branch and boundary-mutation corpus. A separate socketless flow test joins the request adapter and response collector across BEGIN, 25 samples, COMMIT, and all 171 chunks of a 65,536-byte certificate. These are software-model checks only; the component does not establish target-host processing WCET or any cross-host timing guarantee.
