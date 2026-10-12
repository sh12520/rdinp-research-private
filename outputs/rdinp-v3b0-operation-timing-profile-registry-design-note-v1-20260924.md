# V3-B0 per-operation timing profile registry candidate v2

Date: 2026-09-24  
Status: draft, synthetic candidate only; no RTO is frozen or host-qualified.

## Inventory reconciliation

The frozen-shape timing inventory contains 12 logical request/response families over the 24 wire message types. The preregistration RTO table previously listed 11 families: 9 ordinary and 2 freshness-critical. `matrix_finish` was omitted from that table even though the matrix budget separately reserved 2,250 ms for its round trip. The draft now explicitly places `MATRIX_FINISH` in the ordinary 250 ms / 9-attempt / 2,250 ms candidate row. This is a bookkeeping reconciliation, not evidence that 250 ms is a safe or measured bound.

The machine-readable candidate registry expands the table to all 12 inventoried families and binds each request/response type and initiator to the message-attempt reference map. It keeps the current candidate RTO assignments (ordinary 250 ms: 10 families; freshness-critical 80 ms: 2 families), with a fixed per-operation cap of `9 × RTO`. All RTO values remain `CANDIDATE_NOT_FROZEN` by construction.

## Deliberately unresolved fields

For every family, `maxRetryDispatchLagNs`, `maxSemanticResponseLatencyNs`, and `maxSemanticToTerminalLatchLatencyNs` are `null`; they are not zero. The protocol-completion endpoint remains `UNRESOLVED_D11`, and all strict A=9 protocol gates remain blocked. The synthetic 70 ms response example from the separate arithmetic profile is not copied to any operation family because no source justifies using it as a bound across families.

Before freezing, the research owner must approve per-operation RTO classes, select D11 completion semantics, define a defensible D/R endpoint for each family (including the server-initiated CHUNK family in the server's own monotonic clock domain), and reconcile those bounds against TTL, certificate-age, per-trial, and matrix budgets. The registry is not a host run plan and does not authorize endpoint or relay execution.

## Reproduction

The first generated v1 artifact is retained as a preliminary history item. The current v2 schema and profile registry additionally verify exact 24-message attempt-map coverage and recheck every message-schema digest pinned by that map. `build_rdinp_v3b0_operation_timing_profile_registry.py` refuses to overwrite an existing registry and validates the generated JSON against its closed Draft 2020-12 schema. Run `test_rdinp_v3b0_operation_timing_profile_registry.py` before generating v2; then run the v31 content-binding snapshot checker. A valid registry means inventory/schema reconciliation only, not timing qualification.
