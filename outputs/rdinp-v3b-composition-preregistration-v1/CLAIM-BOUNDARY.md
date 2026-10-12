# Claim boundary

## What a future passing V3-B run may support

Under the exact registered clock profile, kernel topology, `B=2` loss model,
resource state machine and 36-trial matrix, the implementation satisfies the
registered agreement, resource, deadline and cleanup invariants.

## What it may not support

- arbitrary wireless loss, delay, reordering or mobility;
- `B>2` or unregistered loss traces;
- Byzantine or crash-fault tolerance;
- multi-resource deadlock freedom;
- more than two negotiating agents;
- publisher authenticity or non-repudiation from SHA-256 alone;
- dynamic discovery;
- a generic 6G latency bound or deployment success probability.

Clock, cross-host application and Linux kernel evidence remain separate claims.
All three must pass before a combined claim is made.

## Current package status

This package makes no V3-B experimental claim. It freezes the design and rejects
formal execution until the dependencies in `FORMAL-RUN-GATE.md` are satisfied.

