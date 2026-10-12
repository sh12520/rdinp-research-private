# Day 19 statistical appendix

## Analysis protocol

- Unit: one seed-level trial; n=400 paired seeds in each condition.
- Binary outcomes: rates with 95% Wilson intervals.
- Paired inference: exact two-sided McNemar test.
- Effect size: paired risk difference with 4,000-resample paired-bootstrap 95% percentile interval.
- Multiplicity: Holm correction across the 15 predeclared focal contrasts.
- Continuous costs: mean ± sample SD and normal-approximation 95% CI of the mean; distributions remain available at seed level.
- Independence applies across generated seeds within one condition. Repeated conditions reuse seeds and are not pooled for inference.

Binary paired differences are discrete and strongly non-normal, so no t-test or equal-variance assumption is used. The exact McNemar test only uses discordant pairs.

## Focal paired contrasts

| Comparison | Metric | n | Full | Baseline | Paired risk difference [95% CI] | Discordant F-only/B-only | raw p | Holm p |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| RDINP-V0.4-full vs A2A-style-one-shot | safeDeterministicDecision | 400 | 0.980 | 0.468 | 0.512 [0.465, 0.560] | 205/0 | <1e-12 | <1e-12 |
| RDINP-V0.4-full vs A2A-style-one-shot | safeDeadlineSuccess | 400 | 0.978 | 0.345 | 0.632 [0.585, 0.680] | 253/0 | <1e-12 | <1e-12 |
| RDINP-V0.4-full vs A2A-style-one-shot | noOversell | 400 | 1.000 | 0.810 | 0.190 [0.152, 0.228] | 76/0 | <1e-12 | <1e-12 |
| RDINP-V0.4-full vs A2A-style-one-shot | resultConsistent | 400 | 0.998 | 0.902 | 0.095 [0.068, 0.125] | 38/0 | 7.276e-12 | 3.638e-11 |
| RDINP-V0.4-full vs A2A-style-one-shot | safeCommitPreservation | 114 | 1.000 | 0.333 | 0.667 [0.579, 0.754] | 76/0 | <1e-12 | <1e-12 |
| RDINP-V0.4-full vs timeout-retry | safeDeterministicDecision | 400 | 0.980 | 0.680 | 0.300 [0.255, 0.345] | 120/0 | <1e-12 | <1e-12 |
| RDINP-V0.4-full vs timeout-retry | safeDeadlineSuccess | 400 | 0.978 | 0.677 | 0.300 [0.255, 0.345] | 120/0 | <1e-12 | <1e-12 |
| RDINP-V0.4-full vs timeout-retry | noOversell | 400 | 1.000 | 0.700 | 0.300 [0.255, 0.345] | 120/0 | <1e-12 | <1e-12 |
| RDINP-V0.4-full vs timeout-retry | resultConsistent | 400 | 0.998 | 0.998 | 0.000 [0.000, 0.000] | 0/0 | 1 | 1 |
| RDINP-V0.4-full vs timeout-retry | safeCommitPreservation | 183 | 1.000 | 0.344 | 0.656 [0.585, 0.727] | 120/0 | <1e-12 | <1e-12 |
| RDINP-V0.4-full vs RDINP-without-REVOKE_PENDING | safeDeterministicDecision | 400 | 0.980 | 0.980 | 0.000 [0.000, 0.000] | 0/0 | 1 | 1 |
| RDINP-V0.4-full vs RDINP-without-REVOKE_PENDING | safeDeadlineSuccess | 400 | 0.978 | 0.520 | 0.458 [0.407, 0.505] | 183/0 | <1e-12 | <1e-12 |
| RDINP-V0.4-full vs RDINP-without-REVOKE_PENDING | noOversell | 400 | 1.000 | 1.000 | 0.000 [0.000, 0.000] | 0/0 | 1 | 1 |
| RDINP-V0.4-full vs RDINP-without-REVOKE_PENDING | resultConsistent | 400 | 0.998 | 0.998 | 0.000 [0.000, 0.000] | 0/0 | 1 | 1 |
| RDINP-V0.4-full vs RDINP-without-REVOKE_PENDING | safeCommitPreservation | 183 | 1.000 | 0.000 | 1.000 [1.000, 1.000] | 183/0 | <1e-12 | <1e-12 |

## Metric definitions

- `safeDeterministicDecision`: both endpoints share CONFIRMED/REJECTED by deadline, with neither oversell nor result inconsistency.
- `safeDeadlineSuccess`: primary intent is confirmed at both endpoints by deadline and capacity is not exceeded.
- `noOversell`: total committed demand does not exceed capacity 100.
- `resultConsistent`: no case where the responder committed while the initiator lacked confirmation by deadline.
- `safeCommitPreservation`: among valid races only, the signed in-window COMMIT is committed without oversell.
- `pendingHoldUnitMs`: demand multiplied by time held specifically after revoke in `REVOKE_PENDING`.

## Limitations

The synthetic generator, fixed retry cap and local competitor transaction limit external validity. Very small p-values can be driven by deterministic mechanism differences and n=400; practical meaning must be read from paired risk differences. Safe preservation uses only the race subset, so its n is reported separately.
