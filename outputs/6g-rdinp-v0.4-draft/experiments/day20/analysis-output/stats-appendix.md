# Day 20 statistical appendix

## Protocol

- Binary preservation uses rates and 95% Wilson intervals.
- The predeclared `65 ms vs immediate release` preservation contrast uses exact McNemar tests.
- The predeclared `65 ms vs hold-to-deadline` cost contrast uses an exact paired sign test because paired costs are zero-inflated and non-normal.
- Effect sizes are paired mean differences with 4,000-resample paired-bootstrap 95% intervals.
- Holm correction covers all six predeclared comparisons.
- Continuous summaries include mean ± sample SD, mean 95% CI, median and IQR in `condition-summary.csv`.

## Predeclared paired contrasts

| Profile | Comparison | Metric | n | Guard | Baseline | Paired difference [95% CI] | Test | raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---|---:|---:|
| mild | slack-65ms vs immediate-release | commitPreservation | 600 | 1.000 | 0.000 | 1.000 [1.000, 1.000] | exact McNemar | <1e-12 | <1e-12 |
| mild | slack-65ms vs hold-to-deadline | pendingHoldUnitMs | 605 | 331.752 | 358.306 | -26.554 [-68.504, 0.000] | exact paired sign | 0.5 | 0.5 |
| moderate | slack-65ms vs immediate-release | commitPreservation | 551 | 1.000 | 0.000 | 1.000 [1.000, 1.000] | exact McNemar | <1e-12 | <1e-12 |
| moderate | slack-65ms vs hold-to-deadline | pendingHoldUnitMs | 605 | 469.299 | 772.324 | -303.025 [-428.876, -189.669] | exact paired sign | 1.192e-07 | 2.384e-07 |
| severe | slack-65ms vs immediate-release | commitPreservation | 350 | 1.000 | 0.000 | 1.000 [1.000, 1.000] | exact McNemar | <1e-12 | <1e-12 |
| severe | slack-65ms vs hold-to-deadline | pendingHoldUnitMs | 605 | 505.063 | 1175.600 | -670.537 [-847.711, -504.744] | exact paired sign | <1e-12 | <1e-12 |

## Assumptions and boundaries

Seeds are independent within a profile; policies are repeated measures and therefore paired. Profiles reuse uniform random tapes but are not pooled into one inferential test. Binary and zero-inflated outcomes make normality and equal-variance assumptions inappropriate, so exact paired tests are used. Very small p-values must be interpreted together with the paired effect and physical occupancy scale.
