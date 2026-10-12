# Day27 strict analysis report

## Analysis question

Does scalar per-resource safety imply all-or-nothing bundle feasibility and bounded progress, and what changes when the reservation authority applies one atomic vector transaction?

## Evidence inventory

- Unit of analysis: paired scenario seed.
- Grid: 4 concurrency levels × 2 resource dimensions × 3 loss levels × 300 seeds × 4 methods = 28,800 method-runs.
- Focal comparison: concurrency 8, dimensions 2, loss 0.15, 300 paired seeds.
- Atomic-vector safety across its 7,200 runs: atomicity violations 0, deadlocks 0, scalar capacity violations 0.

## Focal descriptive results

| Method | Atomicity violation rate | Deadlock rate | Completed bundles mean ± SD | Partial-hold cost mean ± SD | Transmissions mean ± SD |
|---|---:|---:|---:|---:|---:|
| per-resource-eager-commit | 0.890 | 0.000 | 0.847 ± 0.631 | 0.0 ± 0.0 | 10.28 ± 1.57 |
| unordered-hold-and-wait | 0.000 | 0.827 | 0.847 ± 0.631 | 1180.4 ± 616.5 | 10.28 ± 1.57 |
| ordered-hold-and-wait | 0.000 | 0.000 | 1.723 ± 0.448 | 235.6 ± 216.9 | 11.28 ± 1.51 |
| RDINP-atomic-vector | 0.000 | 0.000 | 1.947 ± 0.225 | 0.0 ± 0.0 | 11.54 ± 1.45 |


## Decision

Promote atomic vector reservation as the single-authority multi-resource rule. Scalar capacity checks remain necessary but are not sufficient: eager scalar commits can leave partial durable intent state, while unordered tentative acquisition can form wait-for cycles. Canonical ordering removes circular wait in this model but still exposes partial tentative state and hold cost.

## Statistical boundary

Binary rates use Wilson 95% intervals. Focal paired binary differences use exact McNemar tests; count/cost differences use exact paired sign tests. Effect estimates are paired mean differences with 2,000-resample paired bootstrap 95% intervals; 12 focal contrasts use Holm correction. The simulator is synthetic and the distributed multi-owner case is not tested.
