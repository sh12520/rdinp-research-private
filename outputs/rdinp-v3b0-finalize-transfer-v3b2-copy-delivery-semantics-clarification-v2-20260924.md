# V3-B0 finalize-transfer v3b2 copy-delivery semantics — normative note v2

Status: normative for the unfrozen v3b2 candidate draft v4; it does not authorize a run.

## Why this clarification is needed

The v3b2 model proves delivery of at least one datagram from each contiguous group of three when no direction-specific loss run exceeds `B=2`. It does **not** prove delivery of all three. Therefore language such as “complete ACK group” must not be interpreted as requiring receipt of three physical ACK copies.

The earlier draft v3 incorrectly said that identical wire replays reuse cached replies. Draft v4 replaces that wording with the implemented wire behavior: “identical replay” means repeated physical copies inside the one preregistered triplicate send group. A later application-level resend group for the same finalize-transfer operation is not part of this profile: the wire identity has no separate send-group attempt number with which the adapter could distinguish it from another copy of the same logical request. The adapter suppresses subsequent copies with the same semantic digest and does not retransmit a cached ACK group. This restriction does not change the separately preregistered bounded clock-probe attempt sequence; each probe attempt remains a distinct planned operation.

## Sender and server behavior

1. The sender emits one logical request as exactly three contiguous datagrams with `copyOrdinal` 1, 2, and 3. No second request group for the same logical operation is sent under this profile.
2. The endpoint applies size, canonical-JSON, and request-type checks to each datagram. The first previously unseen copy is then checked against the registered request shape and business rules, dispatched once, and answered with exactly one contiguous group of three response datagrams with response `copyOrdinal` 1, 2, and 3.
3. Subsequent copies with the same semantic request digest are suppressed and do not trigger another dispatch or ACK group. The response's `causedByRequestCopyOrdinal` identifies whichever request copy first reached the server; it may be any value 1, 2, or 3.

## Client completion rule

For each logical operation, the client succeeds when it receives **at least one** schema-valid response copy whose protocol/version, run/trial/probe/transfer identity, operation-specific identity, and accepted/rejected semantics match the outstanding request. It does not wait for all three response copy ordinals. The socketless `LogicalResponseCollector` implements this one-copy completion rule, operation-identity binding, and duplicate/conflict comparison. The client runner must route matching datagrams to the operation's collector and retain it through trial finalization so a later conflicting physical copy invalidates the trial; it must not wait for additional copies to make progress.

For a `SAMPLE_BATCH`, the batch completes only after one acceptable ACK has been received for every expected sample index. For `CERTIFICATE_GET`, it completes only after one acceptable chunk has been received for each expected chunk index and the complete reassembly digest matches. These are logical-operation counts, not physical-copy counts. All required logical responses must arrive before the same immutable absolute phase deadline.

If any required logical response is absent at the deadline, the client does not resend that request in a new triplicate group. It uses the registered bounded abort reserve if the transfer state allows it, then records `ABORTED` only with the identity-bound accepted ACK/authoritative terminal record; otherwise it records `ABORT_UNCONFIRMED` and fails closed.

## Consequence for the model

The existing exhaustive burst proof already checks that every logical request and every logical response has at least one delivered copy for all legal request/response loss-word pairs. That proof supports the one-valid-ACK completion rule above. It does not support an all-three-copies completion rule. No preregistration counts or deadline values change; the implementation and client collector contract must follow this contract before the candidate can be frozen.
