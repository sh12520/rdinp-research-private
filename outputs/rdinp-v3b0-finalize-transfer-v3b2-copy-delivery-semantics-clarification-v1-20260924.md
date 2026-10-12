# V3-B0 finalize-transfer v3b2 copy-delivery semantics clarification

Status: normative clarification for the unfrozen v3b2 candidate; it does not authorize a run.

## Why this clarification is needed

The v3b2 model proves delivery of at least one datagram from each contiguous group of three when no direction-specific loss run exceeds `B=2`. It does **not** prove delivery of all three. Therefore language such as “complete ACK group” must not be interpreted as requiring receipt of three physical ACK copies.

This clarification narrows “identical replay” in the v3 draft to repeated physical copies within the one preregistered triplicate send group. A later application-level resend group for the same finalize-transfer operation is not part of this profile: the wire identity has no separate send-group attempt number with which the adapter could distinguish it from another copy of the same logical request. The adapter suppresses the later duplicate and does not promise to retransmit a cached ACK group. This restriction does not change the separately preregistered bounded clock-probe attempt sequence; each probe attempt remains a distinct planned operation.

## Sender and server behavior

1. The sender emits one logical request as exactly three contiguous datagrams with `copyOrdinal` 1, 2, and 3. No second request group for the same logical operation is sent under this profile.
2. The server validates each datagram, dispatches the first valid copy for the semantic request digest once, and emits exactly one contiguous group of three response datagrams with response `copyOrdinal` 1, 2, and 3.
3. Copies 2 and 3 of the same request group are deduplicated and do not trigger another ACK group. The response's `causedByRequestCopyOrdinal` identifies whichever request copy first reached the server; it may be any value 1, 2, or 3.

## Client completion rule

For each logical operation, the client succeeds when it receives **at least one** schema-valid response copy whose protocol/version, run/trial/probe/transfer identity, operation-specific identity, and accepted/rejected semantics match the outstanding request. It does not wait for all three response copy ordinals. The socketless `LogicalResponseCollector` implements this one-copy completion rule, operation-identity binding, and duplicate/conflict comparison. The client runner must route matching datagrams to the operation's collector and retain it through trial finalization so a later conflicting physical copy invalidates the trial; it must not wait for additional copies to make progress.

For a `SAMPLE_BATCH`, the batch completes only after one acceptable ACK has been received for every expected sample index. For `CERTIFICATE_GET`, it completes only after one acceptable chunk has been received for each expected chunk index and the complete reassembly digest matches. These are logical-operation counts, not physical-copy counts. All required logical responses must arrive before the same immutable absolute phase deadline.

If any required logical response is absent at the deadline, the client does not resend that request in a new triplicate group. It uses the registered bounded abort reserve if the transfer state allows it, then records `ABORTED` only with the identity-bound accepted ACK/authoritative terminal record; otherwise it records `ABORT_UNCONFIRMED` and fails closed.

## Consequence for the model

The existing exhaustive burst proof already checks that every logical request and every logical response has at least one delivered copy for all legal request/response loss-word pairs. That proof supports the one-valid-ACK completion rule above. It does not support an all-three-copies completion rule. No preregistration counts or deadline values change; the implementation and client collector contract must follow this clarification before the candidate can be frozen.
