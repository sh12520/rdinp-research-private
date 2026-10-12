# Day 25 statistical appendix

- Unit: one temporally paired benchmark sample; all methods share the same logical message.
- Timer distributions are right-skewed and contain scheduler outliers, so predeclared paired contrasts use the exact paired sign test.
- Effect sizes are paired mean differences with 2,000-resample paired-bootstrap 95% intervals.
- Holm correction covers all 8 OFFER focal comparisons.
- Descriptive tables report n, mean, sample SD, normal-approximation mean CI, median, IQR, P95, P99 and maximum.
- Byte metrics are deterministic for a fixed message/profile, so inferential p-values are mathematically degenerate; their effect sizes, not significance, carry the engineering meaning.

| Comparison | Metric | n | Difference [95% CI] | raw p | Holm p |
|---|---|---:|---:|---:|---:|
| COSE-ES256 vs JWS-ES256 | artifactBytes | 300 | -228.000000 [-228.000000, -228.000000] | <1e-12 | <1e-12 |
| COSE-Ed25519 vs JWS-Ed25519 | artifactBytes | 300 | -231.670000 [-231.723333, -231.616667] | <1e-12 | <1e-12 |
| COSE-ES256 vs JWS-ES256 | signedWireBytes | 300 | -167.330000 [-167.383333, -167.276667] | <1e-12 | <1e-12 |
| COSE-Ed25519 vs JWS-Ed25519 | signedWireBytes | 300 | -170.670000 [-170.723333, -170.616667] | <1e-12 | <1e-12 |
| JWS-Ed25519 vs JWS-ES256 | signerPathMs | 300 | -0.114253 [-0.128351, -0.099563] | <1e-12 | <1e-12 |
| JWS-Ed25519 vs JWS-ES256 | verifierPathMs | 300 | -0.058998 [-0.073932, -0.044482] | 4.014e-11 | 1.204e-10 |
| COSE-ES256 vs JWS-ES256 | twoEndpointProcessingMs | 300 | +0.012932 [-0.011202, +0.037077] | 0.6034 | 0.773 |
| COSE-Ed25519 vs JWS-Ed25519 | twoEndpointProcessingMs | 300 | +0.000793 [-0.019354, +0.020384] | 0.3865 | 0.773 |
