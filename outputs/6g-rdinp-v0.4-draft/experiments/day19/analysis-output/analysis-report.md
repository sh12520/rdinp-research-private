# Day 19 strict analysis report

## Locked questions and design

1. When a destructive Profile revoke overtakes an already signed COMMIT, does `REVOKE_PENDING` preserve the valid in-flight decision without overselling?
2. Does resource-aware deterministic admission improve safe termination relative to constructed Internet-style exchanges under the same channel realization?
3. What temporary resource-holding cost is introduced by pending protection?

The unit of analysis is one random seed. Each condition uses 400 seeds, and all four methods consume the same immutable loss, delay, demand and revoke draws within a seed. The full grid contains 4 methods × 3 loss rates × 4 revoke rates × 3 deadlines × 400 seeds = 57,600 method-runs.

The two A2A-style methods are constructed mechanism baselines, not normative A2A implementations or performance measurements of A2A.

## Primary numeric summary

Focal condition: packet loss=0.15, revoke probability=0.50, deadline=265 ms; n=400 paired seeds per method.

| Method | Safe deterministic decision | Safe deadline success | Result inconsistency | Resource oversell | Physical tx mean | Pending cost (resource-unit·ms) |
|---|---:|---:|---:|---:|---:|---:|
| A2A式一次发送 | 46.8% | 34.5% | 9.8% | 19.0% | 3.35 | 0.0 |
| 超时重传 | 68.0% | 67.8% | 0.2% | 30.0% | 4.72 | 0.0 |
| 无待决RDINP | 98.0% | 52.0% | 0.2% | 0.0% | 5.63 | 0.0 |
| 完整RDINP | 98.0% | 97.8% | 0.2% | 0.0% | 5.63 | 254.4 |

## Evidence-backed findings

### In-flight COMMIT protection

In the focal condition, the full mechanism safely preserved 100.0% of valid revoke/COMMIT races (n=183 races), compared with 0.0% for the ablation that releases immediately. This isolates the contribution of `REVOKE_PENDING`: both variants otherwise use the same resource reservation and retry rules.

### Safety and deadline outcome

The complete mechanism achieved a safe deterministic-decision rate of 98.0%; the timeout-retry baseline achieved 68.0%. Read this jointly with deadline success and not as a throughput-only comparison: at 220 ms RDINP rejects before sending because the declared 265 ms path cannot fit.

### Cost of protection

The full mechanism's mean pending-only occupancy in the focal condition was 254.4 resource-unit·ms. The immediate-release ablation has zero pending occupancy by construction, but loses valid in-flight commits. This is the measurable safety–utilization trade-off to carry into the next experiment.

## Decision

Keep `REVOKE_PENDING` in the protocol: it is the only tested mechanism that combines valid in-flight COMMIT preservation with ledger no-oversell in the constructed race. Next, replace the synthetic channel tape with Gilbert–Elliott or ns-3 traces and sweep `reservationUntil` slack to locate the minimum protection window that retains coverage.

## Boundaries

- This is a discrete-event mechanism experiment, not a real-radio benchmark.
- Competitor admission is local and noiseless to isolate resource semantics.
- A2A itself does not define the stale resource ledger used by the constructed baselines; no claim about normative A2A performance follows.
- Cryptographic verification, serialization, queueing and scheduler jitter are not timed.
- Bernoulli attempt loss is memoryless; burst correlation remains for the next stage.
