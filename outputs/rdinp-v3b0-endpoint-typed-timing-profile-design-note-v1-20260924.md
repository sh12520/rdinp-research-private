# Endpoint-typed V3-B0 timing profile candidate

Date: 2026-09-24  
Status: additive, synthetic-only candidate; no D11 decision is selected.

## Why this version exists

The prior candidate profile bound `maxSuccessfulResponseLatencyNs` to a semantic-decision cutoff while the review candidate for D11 recommends terminal-latch linearization. This version makes both endpoints explicit and prevents a semantic timing pass from silently serving as a protocol-completion deadline pass.

## Contract fields

`protocolCompletionEndpoint` is one of `UNRESOLVED_D11`, `SEMANTIC_DECISION`, or `TERMINAL_LATCH`. `timingClaimEndpoint` independently names the endpoint measured by a timing claim. The two values may differ only if the report presents both gates and does not infer one from the other.

- `maxSemanticResponseLatencyNs` is measured from the successful `sendto` return for the matched attempt through completed identity/digest/status/response-to-attempt semantic validation.
- `maxSemanticToTerminalLatchLatencyNs` is the additional local monotonic interval from semantic decision to the atomic terminal latch. It is required to derive an L2 completion bound and cannot be defaulted to zero.
- For L1, protocol completion bound is the semantic bound. For L2, it is `maxSemanticResponseLatencyNs + maxSemanticToTerminalLatchLatencyNs`.
- The strict A=9 gate is computed separately for semantic timing and protocol completion: `RTO - (8*D + endpointBound) > 0`. A zero margin fails. With D=100 μs, RTO=80 ms, and semantic bound=70 ms, only 9.2 ms remains for semantic-to-latch work if L2 is selected.
- A schema-valid synthetic profile is never host qualification. `qualificationEligible` and `formalHostRunAllowed` are schema-fixed false.

## Current candidate state

The machine-readable profile deliberately says `protocolCompletionEndpoint=UNRESOLVED_D11` and leaves the latch bound null. The validator therefore reports the semantic-only arithmetic pass, but blocks the protocol-completion gate. This is intentional: it is safer and more accurate than carrying forward a single untyped `Rmax`.

To close D11, the research owner must select the endpoint and update the frozen profile, operation/event schema, raw ledger, reference model, endpoint implementation, and preregistration together. This note does not supply evidence for a real `D`, semantic response, or latch bound; the example numbers remain synthetic.

## Reproduction

Run `python -B outputs/test_rdinp_v3b0_endpoint_typed_timing_profile.py`, then `python -B outputs/validate_rdinp_v3b0_endpoint_typed_timing_profile.py`. The validator refuses to overwrite its result JSON. Expected current gates are `semanticTimingClaimA9Gate=PASS`, `protocolCompletionA9Gate=BLOCKED_D11_ENDPOINT_UNRESOLVED`, and both qualification flags false.
