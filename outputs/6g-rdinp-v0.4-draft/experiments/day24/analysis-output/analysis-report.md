# Day 24 strict analysis report

## Locked questions

1. Under concurrent demand and bounded capacity reduction, which mechanisms avoid capacity violation?
2. Does `REVOKE_PENDING` preserve in-flight commits relative to an otherwise identical RDINP ablation?
3. What utilization, latency and pending-occupancy costs accompany safety?

## Evidence inventory

- Four paired mechanisms, four concurrency levels, four change probabilities, three packet-loss rates and 300 common seeds.
- 57,600 method-runs.
- Unit of analysis: one scenario seed; methods share arrivals, demands, resource change and message tapes within condition.
- Observed capacity 100; declared maximum reduction 25; deterministic lower bound 75; actual reduction 5–25 when change occurs.
- Constructed message baselines isolate missing reservation/version semantics and are not normative A2A implementations.

## Focal numeric summary

Condition: N=8, γ=0.5, packet loss=0.15; 300 paired seeds per method.

| Method | Capacity violation | In-flight preservation (races) | Safe utilization | Mean commits | Mean within-batch P95 latency ms | Pending-only cost |
|---|---:|---:|---:|---:|---:|---:|
| 构造一次发送 | 54.3% | 100.0% (104) | 0.346 | 4.723 | 87.16 | 0.0 |
| 构造固定超时 | 100.0% | 100.0% (169) | 0.000 | 7.453 | 117.97 | 0.0 |
| 无待决RDINP | 0.0% | 0.0% (150) | 0.712 | 3.373 | 104.32 | 0.0 |
| 完整RDINP | 0.0% | 100.0% (150) | 0.760 | 3.650 | 105.48 | 754.2 |

## Findings

Full RDINP and the no-pending ablation maintain zero capacity violations because both use atomic reservation against the signed lower bound. The constructed baselines can commit from stale concurrent offers, and their violation rate rises with concurrency.

The ablation's safety is obtained by rejecting delayed commits after releasing reservations. Full RDINP retains the reservation across revoke and preserves eligible in-flight commits while still keeping committed plus tentative allocation at or below 75. This isolates `REVOKE_PENDING` as a consistency/liveness mechanism rather than the source of no-oversell.

Raw utilization can reward unsafe overcommit, so the primary efficiency view is `safeUtilization`: utilization is set to zero for a scenario that ever enters capacity violation. Full RDINP's pending-only occupancy quantifies the explicit price of preserving in-flight commits.

## Decision

Retain both components: conservative lower-bound admission is responsible for no-oversell, while `REVOKE_PENDING` is responsible for preserving already exposed offers/commits during a resource-version transition. They must remain separate protocol invariants and separate ablations in the paper.

## Limitations

- One resource, one capacity-change event and a perfectly valid lower-bound contract are modelled.
- The constructed baselines are mechanism controls, not measurements of A2A implementations.
- Requests do not retry after resource rejection.
- Queueing, cryptographic cost and distributed storage latency are absent.
- Within-scenario P95 uses at most N confirmed requests and is descriptive; inferential comparisons use paired scenario-level values.
