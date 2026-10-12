# Day27 statistical appendix

| Comparison | Metric | n | Atomic mean | Baseline mean | Difference [95% CI] | Test | Holm p |
|---|---|---:|---:|---:|---:|---|---:|
| RDINP-atomic-vector vs per-resource-eager-commit | bundleAtomicityViolation | 300 | 0.0000 | 0.8900 | -0.8900 [-0.9267, -0.8533] | exact McNemar | <1e-12 |
| RDINP-atomic-vector vs unordered-hold-and-wait | deadlockDetected | 300 | 0.0000 | 0.8267 | -0.8267 [-0.8700, -0.7833] | exact McNemar | <1e-12 |
| RDINP-atomic-vector vs ordered-hold-and-wait | deadlockDetected | 300 | 0.0000 | 0.0000 | +0.0000 [+0.0000, +0.0000] | exact McNemar | 1 |
| RDINP-atomic-vector vs per-resource-eager-commit | scalarCapacityViolation | 300 | 0.0000 | 0.0000 | +0.0000 [+0.0000, +0.0000] | exact McNemar | 1 |
| RDINP-atomic-vector vs unordered-hold-and-wait | scalarCapacityViolation | 300 | 0.0000 | 0.0000 | +0.0000 [+0.0000, +0.0000] | exact McNemar | 1 |
| RDINP-atomic-vector vs ordered-hold-and-wait | scalarCapacityViolation | 300 | 0.0000 | 0.0000 | +0.0000 [+0.0000, +0.0000] | exact McNemar | 1 |
| RDINP-atomic-vector vs per-resource-eager-commit | completedBundles | 300 | 1.9467 | 0.8467 | +1.1000 [+1.0233, +1.1733] | exact paired sign | <1e-12 |
| RDINP-atomic-vector vs unordered-hold-and-wait | completedBundles | 300 | 1.9467 | 0.8467 | +1.1000 [+1.0267, +1.1733] | exact paired sign | <1e-12 |
| RDINP-atomic-vector vs ordered-hold-and-wait | completedBundles | 300 | 1.9467 | 1.7233 | +0.2233 [+0.1767, +0.2700] | exact paired sign | <1e-12 |
| RDINP-atomic-vector vs unordered-hold-and-wait | partialHoldUnitRounds | 300 | 0.0000 | 1180.3867 | -1180.3867 [-1253.2500, -1110.2033] | exact paired sign | <1e-12 |
| RDINP-atomic-vector vs ordered-hold-and-wait | partialHoldUnitRounds | 300 | 0.0000 | 235.6333 | -235.6333 [-259.9100, -211.0767] | exact paired sign | <1e-12 |
| RDINP-atomic-vector vs ordered-hold-and-wait | physicalTransmissions | 300 | 11.5433 | 11.2767 | +0.2667 [+0.2100, +0.3267] | exact paired sign | <1e-12 |

The bootstrap interval describes paired mean effects. Exact sign/McNemar tests use non-tied seed pairs. Holm correction covers the 12 predeclared focal contrasts.
