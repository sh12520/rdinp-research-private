# Statistical appendix

## Design and assumptions

- Network and resource comparisons use 500 and 500 independent seeds respectively.
- Each RDINP observation is paired with its baseline observation using the same seed and condition.
- Primary outcomes are binary; therefore normality and equal-variance assumptions are not applicable.
- Exact McNemar tests compare paired binary outcomes. Paired risk difference is the effect size.
- Effect intervals are percentile 95% paired-bootstrap intervals with 4,000 resamples.
- Within each predeclared comparison family, p-values use Holm correction.
- Proportion error bars in figures are 95% Wilson intervals.

## Confirmatory contrasts

| Contrast | n pairs | RDINP | Baseline | Paired risk difference [95% CI] | Discordant R-only/B-only | raw p | Holm p |
|---|---:|---:|---:|---|---:|---:|---:|
| RDINP minus baseline; pLoss=0.05; deadline=250ms | 500 | 1.000 | 0.998 | 0.002 [0.000, 0.006] | 1/0 | 1 | 1 |
| RDINP minus baseline; pLoss=0.15; deadline=250ms | 500 | 1.000 | 0.920 | 0.080 [0.058, 0.104] | 40/0 | 1.819e-12 | 3.638e-12 |
| RDINP minus baseline; pLoss=0.3; deadline=250ms | 500 | 1.000 | 0.788 | 0.212 [0.176, 0.248] | 106/0 | <1e-12 | <1e-12 |
| RDINP minus baseline; agents=2 | 500 | 1.000 | 1.000 | 0.000 [0.000, 0.000] | 0/0 | 1 | 1 |
| RDINP minus baseline; agents=4 | 500 | 1.000 | 0.946 | 0.054 [0.036, 0.076] | 27/0 | 1.49e-08 | 2.98e-08 |
| RDINP minus baseline; agents=8 | 500 | 1.000 | 0.000 | 1.000 [1.000, 1.000] | 500/0 | <1e-12 | <1e-12 |
| RDINP minus baseline; agents=12 | 500 | 1.000 | 0.000 | 1.000 [1.000, 1.000] | 500/0 | <1e-12 | <1e-12 |

## Descriptive network summary

| p(loss) | deadline | method | confirm rate | deterministic-decision rate | ambiguous-after-commit | tx mean ± SD |
|---:|---:|---|---:|---:|---:|---:|
| 0.05 | 250 ms | A2A-style-best-effort | 99.8% | 99.8% | 0.0% | 4.16 ± 0.41 |
| 0.05 | 302 ms | A2A-style-best-effort | 99.8% | 99.8% | 0.0% | 4.16 ± 0.41 |
| 0.05 | 500 ms | A2A-style-best-effort | 99.8% | 99.8% | 0.0% | 4.16 ± 0.41 |
| 0.15 | 250 ms | A2A-style-best-effort | 92.0% | 92.0% | 3.6% | 4.60 ± 0.80 |
| 0.15 | 302 ms | A2A-style-best-effort | 92.0% | 92.0% | 3.6% | 4.60 ± 0.80 |
| 0.15 | 500 ms | A2A-style-best-effort | 92.0% | 92.0% | 3.6% | 4.60 ± 0.80 |
| 0.30 | 250 ms | A2A-style-best-effort | 78.8% | 78.8% | 9.2% | 5.04 ± 1.15 |
| 0.30 | 302 ms | A2A-style-best-effort | 78.8% | 78.8% | 9.2% | 5.04 ± 1.15 |
| 0.30 | 500 ms | A2A-style-best-effort | 78.8% | 78.8% | 9.2% | 5.04 ± 1.15 |
| 0.05 | 250 ms | RDINP-V0.3 | 0.0% | 100.0% | 0.0% | 0.00 ± 0.00 |
| 0.05 | 302 ms | RDINP-V0.3 | 99.8% | 99.8% | 0.0% | 4.16 ± 0.41 |
| 0.05 | 500 ms | RDINP-V0.3 | 99.8% | 99.8% | 0.0% | 4.16 ± 0.41 |
| 0.15 | 250 ms | RDINP-V0.3 | 0.0% | 100.0% | 0.0% | 0.00 ± 0.00 |
| 0.15 | 302 ms | RDINP-V0.3 | 92.0% | 92.0% | 3.6% | 4.60 ± 0.80 |
| 0.15 | 500 ms | RDINP-V0.3 | 92.0% | 92.0% | 3.6% | 4.60 ± 0.80 |
| 0.30 | 250 ms | RDINP-V0.3 | 0.0% | 100.0% | 0.0% | 0.00 ± 0.00 |
| 0.30 | 302 ms | RDINP-V0.3 | 78.8% | 78.8% | 9.2% | 5.04 ± 1.15 |
| 0.30 | 500 ms | RDINP-V0.3 | 78.8% | 78.8% | 9.2% | 5.04 ± 1.15 |


## Limitations

- Bernoulli packet loss is memoryless and does not reproduce realistic burst correlation.
- The baseline is constructed for mechanism isolation; it is not an implementation benchmark of A2A v1.0.
- Virtual-time costs omit serialization, cryptographic verification, queueing and operating-system jitter.
- Resource demands are synthetic uniform integers and the allocator is greedy, not utility-optimal.
- Very small p-values reflect the synthetic paired model and large n; practical importance should be read from risk differences and confidence intervals.
