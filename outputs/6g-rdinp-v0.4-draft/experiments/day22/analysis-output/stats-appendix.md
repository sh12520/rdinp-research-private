# Day 22 statistical appendix

## Statistical protocol

- Preservation is binary and conditioned on a delivered, deadline-valid revoke/COMMIT race. Rates use 95% Wilson intervals.
- Paired preservation contrasts use exact McNemar tests; effect size is paired risk difference with a 2,000-resample paired-bootstrap 95% interval.
- Pending occupancy is continuous, paired and zero-inflated. Contrasts use exact paired sign tests; effect size is paired mean difference with a paired-bootstrap 95% interval.
- Holm correction is applied across all 18 predeclared profile × baseline × metric comparisons.
- Because outcomes are binary or strongly zero-inflated, parametric normality and equal-variance tests are not appropriate; no unpaired test is used.

## Paired contrasts

| Profile | Comparison | Metric | n pairs | Adaptive | Baseline | Difference [95% CI] | Test | raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---|---:|---:|
| mild | adaptive vs slack-30ms | commitPreservationRate | 600 | 1.000000 | 1.000000 | +0.000000 [+0.000000, +0.000000] | exact McNemar | 1 | 1 |
| mild | adaptive vs slack-30ms | pendingHoldUnitMs | 1000 | 196.545000 | 196.545000 | +0.000000 [+0.000000, +0.000000] | exact paired sign | 1 | 1 |
| mild | adaptive vs slack-50ms | commitPreservationRate | 600 | 1.000000 | 1.000000 | +0.000000 [+0.000000, +0.000000] | exact McNemar | 1 | 1 |
| mild | adaptive vs slack-50ms | pendingHoldUnitMs | 1000 | 196.545000 | 198.925000 | -2.380000 [-6.140000, +0.000000] | exact paired sign | 0.5 | 1 |
| mild | adaptive vs slack-65ms | commitPreservationRate | 600 | 1.000000 | 1.000000 | +0.000000 [+0.000000, +0.000000] | exact McNemar | 1 | 1 |
| mild | adaptive vs slack-65ms | pendingHoldUnitMs | 1000 | 196.545000 | 200.710000 | -4.165000 [-10.745000, +0.000000] | exact paired sign | 0.5 | 1 |
| moderate | adaptive vs slack-30ms | commitPreservationRate | 551 | 0.990926 | 0.960073 | +0.030853 [+0.018149, +0.045372] | exact McNemar | 1.526e-05 | 0.0001984 |
| moderate | adaptive vs slack-30ms | pendingHoldUnitMs | 1000 | 267.532000 | 220.774000 | +46.758000 [+32.370000, +62.091000] | exact paired sign | <1e-12 | <1e-12 |
| moderate | adaptive vs slack-50ms | commitPreservationRate | 551 | 0.990926 | 0.990926 | +0.000000 [+0.000000, +0.000000] | exact McNemar | 1 | 1 |
| moderate | adaptive vs slack-50ms | pendingHoldUnitMs | 1000 | 267.532000 | 262.312000 | +5.220000 [+1.590000, +9.915000] | exact paired sign | 0.03125 | 0.375 |
| moderate | adaptive vs slack-65ms | commitPreservationRate | 551 | 0.990926 | 1.000000 | -0.009074 [-0.018149, -0.001815] | exact McNemar | 0.0625 | 0.6875 |
| moderate | adaptive vs slack-65ms | pendingHoldUnitMs | 1000 | 267.532000 | 283.926000 | -16.394000 [-23.714000, -9.623000] | exact paired sign | 2.384e-07 | 3.338e-06 |
| severe | adaptive vs slack-30ms | commitPreservationRate | 350 | 1.000000 | 0.911429 | +0.088571 [+0.060000, +0.117143] | exact McNemar | 9.313e-10 | 1.397e-08 |
| severe | adaptive vs slack-30ms | pendingHoldUnitMs | 1000 | 305.563000 | 178.286000 | +127.277000 [+98.614000, +158.364000] | exact paired sign | <1e-12 | <1e-12 |
| severe | adaptive vs slack-50ms | commitPreservationRate | 350 | 1.000000 | 0.985714 | +0.014286 [+0.002857, +0.028571] | exact McNemar | 0.0625 | 0.6875 |
| severe | adaptive vs slack-50ms | pendingHoldUnitMs | 1000 | 305.563000 | 259.348000 | +46.215000 [+34.922000, +58.602000] | exact paired sign | <1e-12 | <1e-12 |
| severe | adaptive vs slack-65ms | commitPreservationRate | 350 | 1.000000 | 1.000000 | +0.000000 [+0.000000, +0.000000] | exact McNemar | 1 | 1 |
| severe | adaptive vs slack-65ms | pendingHoldUnitMs | 1000 | 305.563000 | 305.563000 | +0.000000 [+0.000000, +0.000000] | exact paired sign | 1 | 1 |

## Interpretation rule

For preservation, a positive difference favours adaptive. For pending occupancy, a negative difference favours adaptive. A small p-value alone is not evidence of practical value; direction, absolute effect and coverage must agree.
