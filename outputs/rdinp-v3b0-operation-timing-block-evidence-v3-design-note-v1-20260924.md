# RDINP V3-B0 endpoint-aware operation timing evidence block v3

Date: 2026-09-24  
Status: candidate schema and synthetic shape tests only; D11 remains unresolved; no raw-ledger join, host timing measurement, or qualification is claimed.

## Gap this candidate closes

The v2 block schema stores `acceptedResponse.semanticDecisionMonoNs` and describes successful-response latency as ending at semantic acceptance. It does not carry an explicit reference to the initiator's `OPERATION_TERMINAL` event. The raw event candidate already has the needed event identity, sequence, `eventMonoNs`, terminal state, and semantic. Without that reference the derived block cannot independently point to the terminal event whose time would serve as the L2 latch endpoint.

The v3 schema therefore adds explicit `protocolCompletionEndpoint`, `timingClaimEndpoint`, and a closed `terminalEvent` reference containing the event type, record ID, sequence, event time, terminal state, and semantic. The terminal event is the sole authoritative location for the block's terminal state/semantic; v3 does not duplicate them at the top level. It retains receive and semantic-decision times separately.

## Endpoint interpretation

The value `terminalEvent.terminalEventMonoNs` must be copied from the matching initiator-ledger row's `OPERATION_TERMINAL.eventMonoNs`; per the event-ledger contract, that row is sampled in the atomic terminal-latch critical section. A future byte-level verifier must resolve its `eventRecordId` and sequence inside the manifest-bound initiator event log and compare all copied fields exactly.

- `protocolCompletionEndpoint=SEMANTIC_DECISION`: protocol completion and its deadline use the matched accepted response's `semanticDecisionMonoNs`. The unique terminal event remains separately evidenced for exactly-once/ordering checks; it must not silently replace the selected L1 endpoint.
- `protocolCompletionEndpoint=TERMINAL_LATCH`: protocol completion and its deadline use `terminalEvent.terminalEventMonoNs`. For a completed response, the verifier must also retain `semanticDecisionMonoNs` and recompute `Q_latch = terminalEventMonoNs - semanticDecisionMonoNs`; a negative value is invalid.
- `protocolCompletionEndpoint=UNRESOLVED_D11`: the block is representable for diagnostics, but any protocol-deadline gate must return `BLOCKED_D11_ENDPOINT_UNRESOLVED`. A semantic timing-claim pass cannot be promoted to protocol completion.

The timing claim endpoint is recorded separately because a semantic-only measurement may be useful even while the protocol completion contract is unresolved. A mismatch between the bound profile/claim endpoint and the block is a binding error. If a claim endpoint differs from the protocol completion endpoint, it is a distinct measurement claim and cannot by itself prove the protocol deadline gate.

For the selected endpoint time `T` and the matched attempt send return `S`, a future evaluator computes `R = T - S` using only the initiator's monotonic domain and tests strict `T < min(S + RTO, operationDeadline)`. It must verify the immutable operation deadline, endpoint identity, matching response attempt, unique terminal event, terminal-after-semantic order for completed operations, and source bytes. Equality fails. No cross-host monotonic subtraction is allowed.

## Not provided by JSON Schema

The closed schema only checks shape. It cannot prove that the event ID exists in the referenced file, that the timestamp/state/semantic copy matches the raw bytes, that there is exactly one terminal event for the logical operation, that event sequence order reflects the latch linearization, that `eventMonoNs` was sampled in the critical section, or that the selected endpoint matches a hash-pinned profile and preregistration. A future v3 builder/reducer/verifier and frozen claim registry must enforce those joins and recompute all metrics. Host qualification remains false regardless of schema validity.

## Tests and compatibility

`test_rdinp_v3b0_operation_timing_block_v3.py` validates the closed Draft 2020-12 shape, L1/L2/unresolved endpoint enums, required terminal-event identity/time, completion/failure record forms, canonical integer nanoseconds, and rejection of unbound properties. These are synthetic schema tests, not timing or concurrency tests.

This candidate does not edit or replace the v2 schema, reducer, builder, block verifier, preregistration, or wire-message schemas. Before any implementation migration, D11 must be decided; then the raw reducer, builder, per-block evaluator, aggregation input version, reference state machine, and preregistration must be updated together and tested against boundary/race vectors.
