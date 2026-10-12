# Figure catalog

## figure-01-day55-jitter-ecdf.svg

- **Purpose:** show the observed distribution and tail of two different Day55 dispatch diagnostics without implying they are paired or interchangeable.
- **Source / unit:** raw Day55 JSONL; per-execution maximum send jitter (`n=176`) and final-guard dispatch jitter (`n=76`).
- **Caption requirements:** identify the localhost execution environment, define each metric, report both sample counts, and state that the lines are empirical CDFs without confidence bands.
- **Key observation:** both empirical tails extend beyond the 20 ms Day55 diagnostic threshold; the final-guard maximum is 76.850 ms and the send maximum is 46.515 ms.
- **Interpretation checklist:** distinguish the two units; do not call either a worst-case bound; do not infer wireless/cross-host behavior; use only as motivation for a local execution-bound gate.

## figure-02-v3b0-mid-freshness-reserve.svg

- **Purpose:** visualize how a one-time extra age reserve consumes the V3-B0 candidate MID arithmetic margin.
- **Source / unit:** recomputed integer-nanosecond V3-B0 formula; x is hypothetical extra age reserve (ms), y is remaining validity after drift pad and 200 ms guard (ms).
- **Caption requirements:** state candidate inputs (`target=1,000 ms`, `J=25 ms`, `A=9`, `RTO=80 ms`, `rho=100,000 ppb`, validity 10 s, minimum remaining 8 s); no uncertainty bars because this is formula output, not a sampled estimate.
- **Key observation:** the arithmetic boundary is 54.820017 ms; one nanosecond more fails. Day55 maxima, shown as separate markers, are observations from another setup, not transferable limits.
- **Interpretation checklist:** do not sum markers; do not equate guard-dispatch jitter with operation-start delay; retain candidate-only status until a target-host bound is justified.
