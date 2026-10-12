# Day58 v3 formal protocol matrix — statistical appendix

## Design and unit of analysis

- fixed factors: `B={0,1,2}`, direction `{REQUEST,RESPONSE}`, contract case `{IN_BOUND,B_PLUS_ONE}`;
- fixed cells: 12;
- operational replicates: 3 per cell;
- total trials: 36;
- total sends: 72;
- accepted trials: 18;
- deterministic negative-terminal trials: 18;
- randomization: none;
- sampling frame: one Ubuntu 18.04/Linux 5.4 server execution.

The three replicates are operational repeats, not independent samples from a defined population. Population confidence intervals, t-tests, ANOVA, p-values and standardized population effect sizes would create false precision and are not reported. Exact equality gates and descriptive distributions are the appropriate analysis.

## Aggregate gates

| gate | result |
|---|---:|
| preregistered matrix plan | 1/1 |
| fully valid trials | 36/36 |
| semantic oracle | 36/36 |
| exact attempt count | 36/36 |
| exact fault activation | 36/36 |
| exact PCAP records | 36/36 |
| exact wire attempt shape and identity | 36/36 |
| exact server sequence | 36/36 |
| capture counters and zero kernel drops | 36/36 |
| local timing diagnostics | 36/36 |
| aggregate PCAP oracle | 180/180 |

## Exact cell table

| B | direction | case | valid | terminal | attempts | drops | PCAP records per replicate |
|---:|---|---|---:|---|---:|---:|---|
| 0 | REQUEST | IN_BOUND | 3/3 | RESPONSE_ACCEPTED | 1 | 0 | 4,4,4 |
| 0 | REQUEST | B_PLUS_ONE | 3/3 | ASSUMPTION_BOUND_EXCEEDED | 1 | 1 | 1,1,1 |
| 0 | RESPONSE | IN_BOUND | 3/3 | RESPONSE_ACCEPTED | 1 | 0 | 4,4,4 |
| 0 | RESPONSE | B_PLUS_ONE | 3/3 | ASSUMPTION_BOUND_EXCEEDED | 1 | 1 | 3,3,3 |
| 1 | REQUEST | IN_BOUND | 3/3 | RESPONSE_ACCEPTED | 2 | 1 | 5,5,5 |
| 1 | REQUEST | B_PLUS_ONE | 3/3 | ASSUMPTION_BOUND_EXCEEDED | 2 | 2 | 2,2,2 |
| 1 | RESPONSE | IN_BOUND | 3/3 | RESPONSE_ACCEPTED | 2 | 1 | 7,7,7 |
| 1 | RESPONSE | B_PLUS_ONE | 3/3 | ASSUMPTION_BOUND_EXCEEDED | 2 | 2 | 6,6,6 |
| 2 | REQUEST | IN_BOUND | 3/3 | RESPONSE_ACCEPTED | 3 | 2 | 6,6,6 |
| 2 | REQUEST | B_PLUS_ONE | 3/3 | ASSUMPTION_BOUND_EXCEEDED | 3 | 3 | 3,3,3 |
| 2 | RESPONSE | IN_BOUND | 3/3 | RESPONSE_ACCEPTED | 3 | 2 | 10,10,10 |
| 2 | RESPONSE | B_PLUS_ONE | 3/3 | ASSUMPTION_BOUND_EXCEEDED | 3 | 3 | 9,9,9 |

## Timing statistics

“±” denotes sample standard deviation, not standard error.

| metric | n | mean ± SD | median | minimum | maximum | candidate bound |
|---|---:|---:|---:|---:|---:|---:|
| all send-dispatch jitter | 72 | 0.170 ± 0.123 ms | 0.130 ms | 0.037 ms | 0.359 ms | 20 ms |
| per-trial maximum send jitter | 36 | 0.214 ± 0.118 ms | 0.272 ms | 0.037 ms | 0.359 ms | 20 ms |
| guard-dispatch jitter | 18 | 0.287 ± 0.048 ms | 0.289 ms | 0.130 ms | 0.338 ms | 20 ms |
| accepted-response latency | 18 | 11.507 ± 2.329 ms | 11.099 ms | 10.370 ms | 20.762 ms | 30 ms |
| accepted response-guard slack | 18 | 58.289 ± 2.312 ms | 58.609 ms | 49.170 ms | 59.590 ms | larger is better |
| negative terminal-deadline slack | 18 | 19.713 ± 0.048 ms | 19.711 ms | 19.662 ms | 19.870 ms | larger is better |

## Effect magnitude

No population effect size is applicable because there is no stochastic baseline comparison. Mechanism-relevant magnitudes are:

- semantic errors: 0/36;
- injection-count errors: 0/36;
- PCAP record errors: 0/180;
- kernel capture drops: 0/180;
- maximum send-bound utilization: 1.794%;
- maximum guard-bound utilization: 1.691%;
- maximum response-bound utilization: 69.206%;
- minimum response-bound headroom: 9.238160 ms;
- minimum negative-terminal deadline headroom: 19.661858 ms.

## Limitations

1. three repeats do not justify population inference;
2. trial order was fixed and the first trial exhibits a cold-start-like latency increase;
3. only one kernel, iptables implementation, host-load condition and topology were tested;
4. configured netem delay is not identical to a proved end-to-end one-way delay bound;
5. `JRecv` remains an allowance inside the response guard rather than an independently isolated WCET measurement;
6. the experiment validates the transport boundary, not resource allocation or signed multi-agent agreement.

