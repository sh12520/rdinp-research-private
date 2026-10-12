# Day 20 strict analysis report

## Locked questions

1. Under correlated burst loss, what receive-window slack is needed to preserve a signed COMMIT after Profile revoke?
2. How much pending resource occupancy and competitor blocking does each extra millisecond buy?
3. Is the analytical 65 ms guard materially cheaper than holding the reservation until the final deadline while retaining complete in-model coverage?

## Evidence inventory

- Three predeclared Gilbert–Elliott profiles: mild, moderate and severe.
- Nine policies: immediate release, seven fixed slacks, and hold-to-deadline.
- 1000 common random seeds per profile/policy; 27,000 policy-runs.
- Unit of analysis: one seed. Policies are paired within seed and profile.
- Analytical guard: `2 × 20 ms retries + 25 ms maximum one-way delay = 65 ms`.

## Exact numeric summary

| Burst profile | Empirical min slack for ≥99% point coverage | Empirical coverage | 65 ms coverage | 65 ms mean cost | Deadline-hold mean cost | Bound violation rate |
|---|---:|---:|---:|---:|---:|---:|
| mild | 30 | 100.0% | 100.0% | 200.7 | 216.8 | 0.8% |
| moderate | 50 | 99.1% | 100.0% | 283.9 | 467.3 | 11.8% |
| severe | 65 | 100.0% | 100.0% | 305.6 | 711.2 | 49.8% |

## Findings

### Coverage

The 65 ms analytical guard preserved 100% of delivered, deadline-valid revoke/COMMIT races in all three profiles. This is implementation agreement with the configured maximum transport path, not proof that real 6G links obey that bound. Empirical ≥99% point-coverage slacks are profile-dependent and are reported as descriptive tuning candidates, not guaranteed values.

### Cost

Holding until the final deadline adds no preservation beyond 65 ms in this model and is Pareto-dominated whenever its mean occupancy is higher. Therefore `reservationUntil` should be derived from the remaining bounded receive path, not copied from the overall negotiation deadline.

### Conditional guarantee boundary

Gilbert–Elliott bursts create three-consecutive-loss events. Those rows explicitly set `assumptionViolated=1`; increasing reservation slack cannot recover a COMMIT that never arrives within the allowed attempts. Reliability tuning must therefore separate receive-window slack from loss-bound calibration.

## Decision

- Protocol default for this executable profile: `reservationUntil = commitBy + 65 ms`.
- Empirical shorter points may be used only for probabilistic service classes and must retain their measured coverage label.
- Next experiment should infer a slack from online burst-state evidence and compare it with the fixed 65 ms guard under trace replay.

## Limitations

- Gilbert–Elliott parameters are synthetic and not fitted to a real radio trace.
- State transitions occur per transmission attempt rather than continuous physical time.
- Competitor admission is intentionally local and noiseless.
- Selection of the empirical ≥99% point uses the same data used to estimate coverage; it is descriptive, not confirmatory.
- The 65 ms result is conditional on three attempts, 20 ms retry interval and 25 ms maximum delay.
