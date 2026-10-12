# Day 11 strict analysis report

## Locked questions

1. Does the declared worst-case formula equal executable worst-case traces across parameter combinations?
2. Under a deadline shorter than the declared worst-case path, how does deterministic rejection change safety and intent completion relative to a best-effort exchange?
3. Under concurrent stale resource observations, does tentative reservation prevent overselling?

The comparison baseline is a **constructed A2A-style best-effort task exchange**, not the normative A2A protocol. It uses the same four logical messages, retry caps and channel realizations, but has no signed timing-profile admission and no cross-agent tentative reservation.

## Evidence inventory

- Boundary enumeration: 48 executable worst-case configurations.
- Network Monte Carlo: 500 paired seeds × 3 loss probabilities × 3 deadlines × 2 methods = 9000 runs.
- Resource Monte Carlo: 500 paired seeds × 4 concurrency levels × 2 methods = 4000 runs.
- Unit of analysis: one independent random seed; methods are paired within seed and condition.

## Key findings

### Bound validation

All 48/48 configurations matched both the predicted worst-case time and directional transmission budget. This is an executable consistency result over the enumerated grid, not evidence that real wireless channels satisfy the assumed bounds.

### Deadline trade-off

At packet-loss probability 0.15 and deadline 250 ms, RDINP produced a deterministic decision in 100.0% of runs by rejecting before transmission; the best-effort baseline produced one in 92.0%. RDINP's confirmation rate is 0% in this condition by design, while the baseline sometimes completes. The evidence therefore supports a safety/predictability trade-off, not unconditional throughput superiority.

At deadlines 302 and 500 ms, both methods have identical channel-level confirmation rates because they intentionally share the same retry caps and channel realizations. The protocol contribution is admission semantics and explicit recovery, not a claim to improve the physical channel.

### Resource contention

RDINP's no-oversell probability remained 100% at every tested concurrency. The stale-read baseline's no-oversell probability was 94.6% at 4 agents, 0.0% at 8 agents and 0.0% at 12 agents. This supports the need for atomic tentative reservation when resource claims are part of negotiation.

## What changes in the research claim

- Keep: conditional deterministic termination within declared timing/loss/resource assumptions.
- Keep: exact message-budget and worst-case-time accounting on the enumerated grid.
- Keep: tentative reservation prevents ledger oversell in the implemented contention model.
- Do not claim: RDINP has higher confirmation rate in every condition.
- Do not claim: this constructed baseline measures the complete A2A protocol.
- Next decision: replace the synthetic Bernoulli channel with burst-loss traces or Gilbert-Elliott/ns-3 data, then test calibration of the declared bound.
