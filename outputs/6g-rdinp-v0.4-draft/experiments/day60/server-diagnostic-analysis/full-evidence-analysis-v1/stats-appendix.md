# Day60 B2 full-evidence statistical appendix

## Analysis unit

The unit is one preregistered trial. The factorial grid has 24 cells and three sequential operational repetitions per cell. All 72 units are present and valid; there is no missing-value imputation or post-run exclusion.

## Descriptive statistics

| Metric | n | Min | Mean | Median | Max | Sample SD |
|---|---:|---:|---:|---:|---:|---:|
| client elapsed time (ms) | 72 | 28.437752 | 108.731206 | 120.091061 | 170.142707 | 43.020600 |
| deadline slack (ms) | 72 | 223.259438 | 241.268794 | 229.905845 | 278.285453 | 17.578004 |
| maximum send jitter (ms) | 72 | 0.007947 | 0.075080 | 0.103042 | 0.184702 | 0.051280 |

The maximum jitter uses 0.92351% of the frozen 20 ms bound. The minimum deadline slack is 223.259438 ms; every trial is strictly inside its own B-specific deadline.

## Outcome by B

| B | Terminal | n | Mean elapsed (ms) | Min (ms) | Max (ms) |
|---:|---|---:|---:|---:|---:|
| 0 | ASSUMPTION_BOUND_EXCEEDED | 12 | 70.139177 | 70.094483 | 70.167631 |
| 0 | RESOURCE_COMMITTED | 6 | 70.463629 | 67.305991 | 75.698237 |
| 0 | RESOURCE_REJECTED | 6 | 34.738549 | 28.437752 | 40.009087 |
| 1 | ASSUMPTION_BOUND_EXCEEDED | 12 | 120.121443 | 120.090491 | 120.148612 |
| 1 | RESOURCE_COMMITTED | 6 | 113.784813 | 104.315402 | 126.740562 |
| 1 | RESOURCE_REJECTED | 6 | 77.341049 | 71.714547 | 84.362007 |
| 2 | ASSUMPTION_BOUND_EXCEEDED | 12 | 170.125788 | 170.098789 | 170.142707 |
| 2 | RESOURCE_COMMITTED | 6 | 159.940283 | 151.941630 | 168.258755 |
| 2 | RESOURCE_REJECTED | 6 | 127.733329 | 121.874957 | 136.979241 |

The near-50 ms steps in bound-exceeded elapsed time are expected consequences of the frozen retry interval, not estimated causal effects.

## Statistical scope

Inferential tests are not applied. The primary claim is exact conformance of a complete deterministic matrix. Replicates are consecutive executions on one host and do not establish independence or a target population. `cell-summary.csv` supplies mean, sample SD, range, minimum slack and maximum jitter for all 24 cells without turning those descriptive values into population claims.

