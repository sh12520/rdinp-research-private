# Day27 research question lock

## Scope

- One logical reservation authority backed by a serializable transaction.
- Two or three resource dimensions; every intent requires a bundle.
- Concurrent arrivals, bounded message retries and a fixed terminal deadline.
- Distributed ownership and cross-domain commit are explicitly deferred.

## Research question

Under per-dimension capacity safety, are independent resource reservations sufficient to guarantee all-or-nothing intent feasibility and bounded progress?

## Predeclared hypotheses

- H1: eager per-resource commit can preserve every scalar capacity bound while violating bundle atomicity.
- H2: unordered hold-and-wait can preserve scalar capacity bounds while producing wait-for cycles and deadline-only release.
- H3: canonical acquisition order removes circular wait but still creates partial tentative holds and head-of-line blocking.
- H4: one atomic vector reservation over a pinned resource-version snapshot produces no partial state, no wait-for cycle and no scalar oversell; infeasible bundles are rejected as a whole.

## Primary metrics

1. `bundleAtomicityViolation` — at least one intent has committed only a strict subset of its requested dimensions.
2. `deadlockDetected` — the tentative-resource wait-for graph contains a cycle.
3. `scalarCapacityViolation` — any resource dimension exceeds its lower-bound capacity.
4. `completedBundles` — number of intents that commit every requested dimension.
5. `partialHoldUnitRounds` — resource-unit × scheduling-round cost held by incomplete bundles.

The primary safety gate is zero bundle-atomicity violations, zero deadlocks and zero scalar-capacity violations. Throughput is secondary and cannot compensate for a failed safety gate.
