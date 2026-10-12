# RDINP V3-B0 v3 block raw-ledger evaluator candidate

Date: 2026-09-24  
Status: local synthetic candidate only; no host evidence or protocol guarantee is claimed.

## What the evaluator checks

`evaluate_rdinp_v3b0_operation_timing_block_v3.py` validates the v3 closed block schema, checks caller-supplied SHA-256 pins for the timing profile, preregistration, inventory, and initiator ledger, verifies the initiator ledger's canonical bytes/hash chain/schema/timestamps, and requires the block's operation event IDs to exactly cover the raw ledger rows for that logical operation. It re-runs the one-endpoint reducer, checks each send and the unique `OPERATION_TERMINAL` reference against the raw row, and verifies that block operation start/deadline equal the reducer's first successful send and `start + A*RTO`.

Peer event IDs are checked only against the peer IDs listed in the block; peer bytes are not provided. The evaluator does not verify a manifest, trusted preregistration approval, actual instrumentation placement, cross-endpoint equality, relay/PCAP continuity, or a host run.

## Separate completion and failure observations

For a completed operation, L1 uses the accepted response's semantic-decision time. L2 uses the separately referenced terminal-latch event and retains `Q_latch = terminal - semantic`. Endpoint-specific timing bounds and the strict per-attempt/operation cutoff are checked separately; equality at the cutoff fails. `UNRESOLVED_D11` remains blocked even if an L1 measurement candidate passes.

For either terminal state, `terminalOutcomeDeadlineGate` compares the raw terminal event to the immutable operation deadline. A synthetic terminal strictly before that deadline is reported as `PASS_SYNTHETIC_TERMINAL_BEFORE_DEADLINE`; equality and lateness fail. This is deliberately separate from `timingClaimGate`: a `FAILED` operation has no accepted successful response, so it cannot pass a successful-response latency claim. The observation does not establish that a refusal/abort reached the peer, that participants agreed on it, or that the failure path has a registered worst-case execution-time/reserve bound. Those require separate protocol semantics, cross-endpoint evidence, and a preregistered failure-terminalization budget.

## Tests and limits

The synthetic tests include a failed terminal before the global deadline, at the deadline, and after it, as well as success-path L1/L2 endpoint binding, unresolved D11, missing L2 bound, raw reference mismatch, and ledger tampering. They exercise arithmetic and evidence binding only; they are not a timing benchmark, reliability estimate, or qualification run.

No existing v2 builder, reducer, schema, preregistration, or remote evidence was rewritten. A production migration still requires an explicit D11 decision, the failure-terminalization contract and budget, peer-ledger join, immutable manifest/claim binding, runtime instrumentation review, and coordinated endpoint tests before any formal host run.
