# Statistical appendix

## Unit and completeness

- Unit: one logical UDP request/response probe.
- Planned probes: 25.
- Successful timestamp samples: 21.
- Right-censored timeouts at 2 s: 4 (sequences 3, 11, 22, 23).
- Independent runs: 1.

## Exact descriptive statistics

| Metric | Value |
|---|---:|
| Successful responses | 21/25 (84%) |
| Timeouts | 4/25 (16%) |
| Timeout Wilson 95% interval | 6.40%–34.65% |
| RTT mean ± sample SD | 3.877 ± 1.098 ms |
| RTT min / Q1 / median / Q3 / max | 2.881 / 3.164 / 3.634 / 4.067 / 7.847 ms |
| Interval-width mean ± sample SD | 7.877 ± 1.098 ms |
| Width min / Q1 / median / Q3 / max | 6.881 / 7.164 / 7.634 / 8.067 / 11.847 ms |
| Offset intersection | [39.713920, 46.557824] ms |
| Diagnostic absolute expiry bound | 46.657824 ms |

The Wilson interval is included only as a descriptive binomial interval.  Its
independence and stationary-probability assumptions are not established, so it
must not be generalized to the target network.

## Inferential-analysis decision

No significance test, model comparison effect size or multiple-comparison
procedure is justified.  There is one run, the probes are temporally ordered,
timeouts are censored, and there is no randomized comparator.  Reporting a
p-value would create false precision.  The decision-changing evidence is the
exact client/server sequence identity, not an inferential contrast.

## Reproducibility

`generate_analysis.py` regenerates `data-summary.json`, source hashes and both
SVG figures from the retained client certificate and the extracted raw server
JSONL.  The original server archive, hash sidecar and terminal screenshot are
also retained under `sources/`.
