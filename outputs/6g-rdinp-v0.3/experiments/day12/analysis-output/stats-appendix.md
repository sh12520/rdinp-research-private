# Statistical appendix

## Statistical unit and tests

- Unit of analysis: one independent calibration seed, not one packet or negotiation.
- Strategies are paired within seed, regime and held-out test trace.
- Violation-rate distributions are bounded and often zero-inflated, so parametric normality is not assumed.
- Exact paired sign tests assess direction across non-tied seeds.
- Effect size is the paired mean violation-rate difference with a 4,000-resample paired-bootstrap 95% interval.
- Holm correction is applied separately to the three model-specification contrasts and six estimator contrasts.
- Summary uncertainty uses bootstrap 95% confidence intervals over calibration seeds.

## Confirmatory contrasts

Negative paired differences favor the first strategy because lower violation rate is better.

| family | regime | contrast | n pairs | mean difference [95% CI] | better/worse/tied seeds | raw p | Holm p |
|---|---|---|---:|---|---:|---:|---:|
| model-specification | mild | GE_TRAIN_MAX minus IID_TRAIN_MAX | 200 | -0.0138 [-0.0149, -0.0127] | 194/0/6 | <1e-12 | <1e-12 |
| model-specification | moderate | GE_TRAIN_MAX minus IID_TRAIN_MAX | 200 | -0.0750 [-0.0780, -0.0721] | 200/0/0 | <1e-12 | <1e-12 |
| model-specification | severe | GE_TRAIN_MAX minus IID_TRAIN_MAX | 200 | -0.2048 [-0.2104, -0.1991] | 200/0/0 | <1e-12 | <1e-12 |
| estimator | mild | GE_TRAIN_MAX minus GE_RUN_P95 | 200 | -0.0031 [-0.0036, -0.0026] | 105/0/95 | <1e-12 | <1e-12 |
| estimator | moderate | GE_TRAIN_MAX minus GE_RUN_P95 | 200 | -0.0183 [-0.0196, -0.0170] | 198/0/2 | <1e-12 | <1e-12 |
| estimator | severe | GE_TRAIN_MAX minus GE_RUN_P95 | 200 | -0.0631 [-0.0657, -0.0606] | 200/0/0 | <1e-12 | <1e-12 |
| estimator | mild | GE_MAX_PLUS_2 minus GE_TRAIN_MAX | 200 | -0.0009 [-0.0011, -0.0006] | 37/0/163 | 1.455e-11 | 1.455e-11 |
| estimator | moderate | GE_MAX_PLUS_2 minus GE_TRAIN_MAX | 200 | -0.0014 [-0.0018, -0.0011] | 55/0/145 | <1e-12 | <1e-12 |
| estimator | severe | GE_MAX_PLUS_2 minus GE_TRAIN_MAX | 200 | -0.0014 [-0.0017, -0.0010] | 52/0/148 | <1e-12 | <1e-12 |

## Exact descriptive summary

| regime | strategy | n | mean violation ± SD | 95% CI | mean B | mean tx budget | mean WCET |
|---|---|---:|---|---|---:|---:|---:|
| mild | GE_MAX_PLUS_2 | 200 | 0.0003 ± 0.0012 | [0.0001, 0.0005] | 7.46 | 33.85 | 962.6 ms |
| mild | GE_RUN_P95 | 200 | 0.0043 ± 0.0046 | [0.0036, 0.0049] | 3.50 | 18.00 | 527.0 ms |
| mild | GE_TRAIN_MAX | 200 | 0.0011 ± 0.0024 | [0.0008, 0.0015] | 5.46 | 25.85 | 742.6 ms |
| mild | IID_TRAIN_MAX | 200 | 0.0149 ± 0.0083 | [0.0138, 0.0160] | 1.92 | 11.66 | 353.1 ms |
| moderate | GE_MAX_PLUS_2 | 200 | 0.0007 ± 0.0016 | [0.0005, 0.0009] | 14.26 | 61.03 | 1713.2 ms |
| moderate | GE_RUN_P95 | 200 | 0.0204 ± 0.0100 | [0.0190, 0.0218] | 6.33 | 29.30 | 837.3 ms |
| moderate | GE_TRAIN_MAX | 200 | 0.0021 ± 0.0034 | [0.0016, 0.0026] | 12.26 | 53.03 | 1493.2 ms |
| moderate | IID_TRAIN_MAX | 200 | 0.0771 ± 0.0220 | [0.0740, 0.0800] | 3.57 | 18.28 | 534.6 ms |
| severe | GE_MAX_PLUS_2 | 200 | 0.0026 ± 0.0035 | [0.0021, 0.0031] | 27.76 | 115.04 | 3193.0 ms |
| severe | GE_RUN_P95 | 200 | 0.0671 ± 0.0195 | [0.0644, 0.0698] | 12.15 | 52.59 | 1478.3 ms |
| severe | GE_TRAIN_MAX | 200 | 0.0040 ± 0.0048 | [0.0033, 0.0047] | 25.76 | 107.04 | 2973.0 ms |
| severe | IID_TRAIN_MAX | 200 | 0.2088 ± 0.0415 | [0.2032, 0.2145] | 7.23 | 32.93 | 937.1 ms |


## Limitations

- Gilbert–Elliott parameters are synthetic and predeclared; they are not fitted to a measured 6G trace.
- Training and test traces share the same stationary model, so real distribution shift is not represented.
- Each message samples the burst at a fixed 64-packet block boundary; this is reproducible but abstracts traffic timing.
- A finite Monte Carlo non-violation rate is not proof of an absolute bound.
- The declared WCET includes retry, delay, processing and skew terms but omits queueing and cryptographic runtime measurements.
