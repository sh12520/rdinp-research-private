# Day27 figure catalog

## figure-01-bundle-atomicity-vs-concurrency.svg

- Purpose: test whether scalar-safe methods can still leave partial durable bundles.
- Data: 2 dimensions, loss 0.15, 300 seeds per point; Wilson 95% intervals.
- Notice: eager per-resource commit is the only method allowed to retain a strict subset.
- Decision implication: per-resource commit cannot implement intent-level atomicity.

## figure-02-deadlock-vs-concurrency.svg

- Purpose: isolate circular wait from capacity oversell.
- Data: same slice and intervals as Figure 1.
- Notice: unordered hold-and-wait forms cycles; canonical order and atomic vector do not.
- Decision implication: canonical order is a useful fallback, but it is weaker than atomic bundle reservation.

## figure-03-completed-bundles-vs-concurrency.svg

- Purpose: show liveness/throughput after the safety metrics are checked.
- Data: mean completed bundles per scenario with normal-approximation 95% intervals.
- Notice: completion cannot be interpreted alone because eager partial commits are unsafe.
- Decision implication: compare throughput only among mechanisms that pass the safety gate.

## figure-04-partial-hold-cost-vs-concurrency.svg

- Purpose: quantify resource-unit×round cost caused by incomplete partial bundles.
- Data: scenario means with normal-approximation 95% intervals.
- Notice: atomic vector has no strict-subset tentative state; sequential holds do.
- Decision implication: all-or-none reservation removes both circular wait and partial-hold cost at the coordinator.
