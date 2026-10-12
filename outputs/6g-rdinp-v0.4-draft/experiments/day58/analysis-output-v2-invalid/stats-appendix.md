# Day58 v2 statistical appendix

## Design and comparison units

- fixed factors: `B={0,1,2}`, direction `{REQUEST,RESPONSE}`, contract case `{IN_BOUND,B_PLUS_ONE}`;
- fixed cells: 12;
- operational replicates: 3 per cell;
- total trials: 36;
- randomization: none;
- sampling frame: one Ubuntu 18.04 / Linux 5.4 server execution;
- primary binary criterion: all preregistered per-trial gates pass;
- lower is better for jitter and packet loss outside the injected rule; exact equality is required for fault activation and attempt counts.

The three replicates are repeated deterministic executions, not independent draws from a defined population. Therefore t-tests, ANOVA, rank tests, p-values, population confidence intervals and standardized population effect sizes are not justified. Reporting inferential statistics would create false precision. Exact counts and descriptive distributions are reported instead.

## Validator correction audit

The original validator produced 27/36 fully valid trials. The offline correction accepts both the singular and plural tcpdump grammar:

```text
(\d+) packets? captured
(\d+) packets? received by filter
(\d+) packets? dropped by kernel
```

No oracle, threshold, schedule formula, attempt rule, PCAP rule, DROP expectation or raw evidence was changed. The corrected result is 30/36 fully valid trials, with the same 30/36 semantic and exact-fault gates.

## Exact cell results after parser correction

| B | direction | contract case | valid / 3 | semantic matches / 3 | mean observed-minus-expected drops |
|---:|---|---|---:|---:|---:|
| 0 | REQUEST | IN_BOUND | 3 | 3 | 0 |
| 0 | REQUEST | B_PLUS_ONE | 3 | 3 | 0 |
| 0 | RESPONSE | IN_BOUND | 3 | 3 | 0 |
| 0 | RESPONSE | B_PLUS_ONE | 3 | 3 | 0 |
| 1 | REQUEST | IN_BOUND | 0 | 0 | +1 |
| 1 | REQUEST | B_PLUS_ONE | 3 | 3 | 0 |
| 1 | RESPONSE | IN_BOUND | 3 | 3 | 0 |
| 1 | RESPONSE | B_PLUS_ONE | 3 | 3 | 0 |
| 2 | REQUEST | IN_BOUND | 0 | 0 | +1 |
| 2 | REQUEST | B_PLUS_ONE | 3 | 3 | 0 |
| 2 | RESPONSE | IN_BOUND | 3 | 3 | 0 |
| 2 | RESPONSE | B_PLUS_ONE | 3 | 3 | 0 |

The observed difference between request and response in-bound cells for `B>0` is fully confounded with the injector implementation and must not be interpreted as a protocol direction effect.

## Outcome and capture summaries

| quantity | value |
|---|---:|
| `RESPONSE_ACCEPTED` | 12 |
| `ASSUMPTION_BOUND_EXCEEDED` | 24 |
| expected accepted outcomes | 18 |
| expected bound-exceeded outcomes | 18 |
| injector-invalid intended-accept trials | 6 |
| PCAP packet records | 162 |
| tcpdump captured | 162 |
| tcpdump received by filter | 162 |
| tcpdump dropped by kernel | 0 |

The outcome imbalance (12/24 rather than 18/18) is exactly accounted for by the six injector-invalid in-bound trials.

## Timing diagnostics

All values are milliseconds. “±” denotes sample standard deviation, not standard error.

| diagnostic | n | mean ± SD | median | IQR | range | candidate bound |
|---|---:|---:|---:|---:|---:|---:|
| maximum send jitter per trial | 36 | 0.094229 ± 0.037610 | 0.085523 | 0.050874–0.128381 | 0.043506–0.157764 | 20 |
| guard-dispatch jitter for negative terminals | 24 | 0.123406 ± 0.028910 | 0.110894 | 0.100721–0.146628 | 0.077751–0.170066 | 20 |

Guard jitter exists only for the 24 negative terminals. The six injector-invalid trials are included because the measurement still describes local scheduler behavior, although they do not contribute valid protocol semantics.

## Effect magnitude and limitations

- injector defect magnitude: exactly one excess dropped request in 6/6 affected trials;
- operational repeatability: the same defect occurred in all three replicates of both affected cells;
- maximum send-bound utilization: 0.789%;
- maximum guard-bound utilization: 0.850%;
- kernel capture loss: 0/162 packet records.

Limitations:

1. three replicates are insufficient for population inference and were not randomized;
2. only one host, kernel, iptables version, load level and topology were tested;
3. `JRecv` was an explicit response-guard allowance, not an independently timestamped component;
4. no netfilter tracepoints were collected, so the exact internal cause of `connbytes` behavior remains inferred;
5. the six invalid cells cannot be imputed from neighboring cells.
