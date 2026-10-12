# Statistical appendix

## Unit and completeness

- Unit of analysis: one preregistered diagnostic trial.
- Planned and observed units: 72.
- Valid units: 72.
- Missing or invalid units in the reported summary: zero.
- Replicate structure: three operational repetitions per factor cell, but per-trial measurements are unavailable locally.

## Exact descriptive results

| Terminal | Count | Fraction |
|---|---:|---:|
| ASSUMPTION_BOUND_EXCEEDED | 36 | 0.5000 |
| RESOURCE_COMMITTED | 18 | 0.2500 |
| RESOURCE_REJECTED | 18 | 0.2500 |

Gate pass proportion is 72/72. This is an exact result for the executed matrix. A binomial confidence interval would answer a different sampling question and is not reported.

Maximum client elapsed time is 170.142707 ms. Compared conservatively with the smallest candidate deadline of 300 ms, the minimum known slack is 129.857293 ms, or 43.2858% of that deadline.

Maximum send jitter is 184,702 ns = 0.184702 ms. Relative to the 20 ms declared bound, observed maximum utilization is 0.92351%, leaving 19.815298 ms.

## Timing-contract contrasts

| B | Old deadline (ms) | Predicted final replay (ms) | Old violation (ms) | Candidate deadline (ms) | Candidate analytical margin (ms) |
|---:|---:|---:|---:|---:|---:|
| 0 | 90 | 160 | 70 | 300 | 140 |
| 1 | 140 | 210 | 70 | 350 | 140 |
| 2 | 190 | 260 | 70 | 400 | 140 |

These are formula-derived contrasts, not observed means. They justify rejecting the old formula but do not estimate a latency distribution.

## Inferential-statistics blocker

No per-trial elapsed times or jitter values are present in the locally available artifact. Consequently mean, standard deviation, quantiles, confidence intervals, paired comparisons across directions/epochs and outlier diagnostics cannot be computed. No p-values or effect-size estimates are reported.

