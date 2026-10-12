# Day 24 statistical appendix

## Protocol

- Binary capacity violation uses rates and 95% Wilson intervals; paired contrasts use exact McNemar tests.
- Utilization, latency, preservation fraction and occupancy are paired, bounded or zero-inflated; contrasts use exact paired sign tests.
- Effect sizes are paired mean/risk differences with 2,000-resample paired-bootstrap 95% intervals.
- Holm correction covers all 9 predeclared focal comparisons.
- Summaries include mean, sample SD, mean 95% CI, median and IQR in `condition-summary.csv`.
- No unpaired test is used because methods share each scenario tape.

## Focal paired contrasts

| Comparison | Metric | n | Full | Baseline | Difference [95% CI] | Test | raw p | Holm p |
|---|---|---:|---:|---:|---:|---|---:|---:|
| full vs constructed-message-one-shot | capacityViolation | 300 | 0.0000 | 0.5433 | -0.5433 [-0.5967, -0.4867] | exact McNemar | <1e-12 | <1e-12 |
| full vs constructed-fixed-timeout | capacityViolation | 300 | 0.0000 | 1.0000 | -1.0000 [-1.0000, -1.0000] | exact McNemar | <1e-12 | <1e-12 |
| full vs RDINP-without-REVOKE_PENDING | capacityViolation | 300 | 0.0000 | 0.0000 | +0.0000 [+0.0000, +0.0000] | exact McNemar | 1 | 1 |
| full vs constructed-message-one-shot | safeUtilization | 300 | 0.7604 | 0.3465 | +0.4139 [+0.3703, +0.4582] | exact paired sign | <1e-12 | <1e-12 |
| full vs constructed-fixed-timeout | safeUtilization | 300 | 0.7604 | 0.0000 | +0.7604 [+0.7504, +0.7706] | exact paired sign | <1e-12 | <1e-12 |
| full vs RDINP-without-REVOKE_PENDING | safeUtilization | 300 | 0.7604 | 0.7125 | +0.0479 [+0.0340, +0.0629] | exact paired sign | 1.877e-07 | 3.754e-07 |
| full vs RDINP-without-REVOKE_PENDING | inFlightPreservationRate | 106 | 1.0000 | 0.0000 | +1.0000 [+1.0000, +1.0000] | exact paired sign | <1e-12 | <1e-12 |
| full vs RDINP-without-REVOKE_PENDING | pendingHoldUnitMs | 300 | 754.1900 | 0.0000 | +754.1900 [+652.0233, +867.2933] | exact paired sign | <1e-12 | <1e-12 |
| full vs constructed-fixed-timeout | p95ConfirmedLatencyMs | 300 | 105.4833 | 117.9700 | -12.4867 [-14.4033, -10.6233] | exact paired sign | <1e-12 | <1e-12 |

## Metric boundaries

- `capacityViolation`: committed demand exceeds actual capacity at change or commit.
- `safeUtilization`: committed/final capacity if no violation occurred, otherwise zero.
- `inFlightPreservationRate`: accepted in-flight commits divided by eligible races within a scenario.
- `pendingHoldUnitMs`: demand-time area only while state is `REVOKE_PENDING`.
- `p95ConfirmedLatencyMs`: nearest-rank P95 among confirmed requests in one scenario; missing when none confirm.
