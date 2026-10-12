# Day58 v3 protocol matrix freeze

Status: design was frozen after v3 injector calibration v2 passed 24/24. The formal v3 protocol matrix was then run exactly once and passed 36/36; this file retains the preregistered design and records the post-run decision below.

## Scientific question

Under bounded one-way delay, exact bounded consecutive loss and explicit local scheduling bounds, does the absolute-schedule UDP mechanism accept the response by attempt `B+1` when losses are within `B`, and deterministically terminate without false success when losses reach `B+1`?

## Fixed matrix

```text
B              = {0,1,2}
direction      = {REQUEST,RESPONSE}
contractCase   = {IN_BOUND,B_PLUS_ONE}
replicate      = {1,2,3}
total          = 36 trials
```

For each trial:

```text
A = maxAttempts = B + 1
N = B       for IN_BOUND
N = B + 1   for B_PLUS_ONE
```

The injector is a newly created, per-trial `xt_limit --limit 1/hour --limit-burst N` DROP rule. Setup must probe burst values 1, 2 and 3 before evidence creation. Calibration evidence is not reused as protocol evidence.

## Timing contract retained from Day58 v2

| term | value |
|---|---:|
| absolute retry interval `R` | 50 ms |
| final-send response bound `S` | 30 ms |
| send-dispatch diagnostic `JSend` | 20 ms |
| receive allowance `JRecv` | 20 ms |
| negative-terminal dispatch diagnostic `JGuard` | 20 ms |

```text
responseGuard = B*R + JSend + S + JRecv
terminalDeadline = responseGuard + JGuard
maxAttempts = B + 1
```

## Semantic oracle

| contract case | programmed drops | required terminal | required accepted response |
|---|---:|---|---|
| `IN_BOUND` | `B` | `RESPONSE_ACCEPTED` | attempt `B+1` |
| `B_PLUS_ONE` | `B+1` | `ASSUMPTION_BOUND_EXCEEDED` | none |

Exactly `B+1` sends are required in both cases. A local timing violation is `LOCAL_SCHEDULER_OVERRUN`, not a semantic pass or link failure.

## Exact PCAP packet-count oracle

Tcpdump observes the router's Linux `any` interface. Let `A=B+1` and `N` be the programmed initial drops.

```text
REQUEST loss:
  IN_BOUND:  N + 2 request records + 2 response records = B + 4
  B_PLUS_ONE: all A requests are ingress-only            = B + 1

RESPONSE loss:
  all requests cross twice; dropped responses appear once;
  surviving responses cross twice
  records = 2A + N + 2(A-N) = 4A-N

  IN_BOUND:  3B + 4
  B_PLUS_ONE: 3(B+1)
```

Frozen expected counts:

| B | REQUEST / IN_BOUND | REQUEST / B_PLUS_ONE | RESPONSE / IN_BOUND | RESPONSE / B_PLUS_ONE |
|---:|---:|---:|---:|---:|
| 0 | 4 | 1 | 4 | 3 |
| 1 | 5 | 2 | 7 | 6 |
| 2 | 6 | 3 | 10 | 9 |

Across the full 36-trial matrix, the frozen aggregate expectation is 180 PCAP packet records.

## Capture-control change

The v2 file-size-stability drain rule is replaced for v3 protocol trials:

1. start tcpdump with the exact expected record count for the fixed cell;
2. wait within a fixed deadline for tcpdump to exit after that count;
3. on timeout, send SIGINT, preserve partial evidence and fail the matrix;
4. require `PCAP packet records = tcpdump captured = expected`;
5. require every payload identity and attempt sequence to match the trial oracle;
6. require `tcpdump dropped by kernel = 0`;
7. record `received by filter - captured` as a diagnostic, not as the content-completeness oracle.

This rule directly addresses the single 313-versus-312 accounting discrepancy observed during calibration without weakening the packet-level evidence gate.

## Aggregate authorization gate

The v3 protocol matrix passes only if all 36 trials satisfy:

- semantic oracle;
- exact attempt count;
- exact fault activation;
- exact server/client attempt sequence;
- exact topology-derived PCAP record count;
- cross-layer trial identity;
- zero kernel capture drops;
- local timing diagnostics.

Any failure stops the one-shot matrix, preserves evidence, and prohibits automatic rerun or selective replacement.

## Post-run decision — 2026-09-17

The single authorized v3 protocol matrix run satisfied the frozen authorization gate:

- `expectedTrials = observedTrials = 36` and all 36 trial records were valid;
- all 18 `IN_BOUND` trials terminated as `RESPONSE_ACCEPTED` on the required attempt;
- all 18 `B_PLUS_ONE` trials terminated as `ASSUMPTION_BOUND_EXCEEDED` without false success;
- exact attempt, fault activation, server sequence, wire-shape, semantic and timing gates passed in every trial;
- aggregate PCAP records were exactly `180/180`; tcpdump reported `180 captured`, `180 received` and `0 dropped`;
- maximum observed send-dispatch jitter was 358,781 ns and maximum guard-dispatch jitter was 338,142 ns, both below the frozen 20 ms diagnostic bounds;
- maximum accepted-response latency was 20,761,840 ns, below the frozen 30 ms response bound.

Decision: `FORMAL_V3_MATRIX_PASS` for the tested execution domain. This is evidence for the bounded-loss transport mechanism, not a universal wireless-network guarantee. It does not yet validate changing resource availability, multi-agent resource feasibility, signatures, heterogeneous hosts or dynamic discovery. The analysis, hashes, per-trial table and figures are in `analysis-output-v3-protocol/`.
