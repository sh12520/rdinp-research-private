# Day58 v3 formal protocol matrix — strict evidence analysis

## Analysis question

Under two router egresses configured with 5 ms netem delay, bounded initial loss `B∈{0,1,2}`, and explicit local scheduling allowances, does the absolute-schedule UDP mechanism satisfy both sides of the deterministic boundary?

1. With exactly `B` initial losses, does attempt `B+1` produce one accepted matching response before the guard?
2. With exactly `B+1` initial losses, does the client stop after `B+1` sends and emit `ASSUMPTION_BOUND_EXCEEDED` before the terminal deadline?

The unit of analysis is one fixed trial. The matrix contains 12 fixed cells and three operational replicates per cell. This is deterministic mechanism verification on one host, not randomized population sampling.

## Evidence integrity

- downloaded result archive: 27,235 bytes;
- archive SHA-256: `22f930e985021d05e07586d889a39b96ce6bbf4d13cd24e74c305efea5f96eac`;
- archive entries: 292;
- extracted files: 291;
- frozen validation JSON SHA-256: `481c144c2a772ba3ff0f4c47546cfc80b0f0285f6f76b841f68097835873ccb2`;
- expected/observed trials: 36/36;
- frozen validator: `valid=true`, `errors=[]`;
- preregistered/observed PCAP records: 180/180.

The downloaded archive and extracted evidence were not modified. Additional analysis reads the frozen validation result and client logs and writes only to this separate analysis directory.

## Primary findings

### 1. Both deterministic terminal classes pass in every fixed cell

- `IN_BOUND`: 18/18 trials ended in `RESPONSE_ACCEPTED` at attempt `B+1`.
- `B_PLUS_ONE`: 18/18 trials ended in `ASSUMPTION_BOUND_EXCEEDED` after exactly `B+1` sends and no accepted response.
- no `LOCAL_SCHEDULER_OVERRUN`, extra attempt, late accepted response or post-terminal send was observed.
- exact semantic oracle, attempt count, server sequence and fault activation gates are all 36/36.

This is the first complete Day58 protocol pass. It replaces neither the preserved v2 invalid-injector evidence nor the independent v3 calibration evidence.

### 2. Cross-layer packet evidence is exact, not merely nonempty

Every trial matches its preregistered packet-record oracle and per-attempt wire shape. Across the full matrix:

- PCAP records: 180;
- tcpdump captured: 180;
- tcpdump received by filter: 180;
- tcpdump dropped by kernel: 0;
- trials with capture-accounting delta: 0;
- exact PCAP count, identity, five-tuple and attempt shape: 36/36.

The evidence therefore supports the intended initial-loss condition for every tested cell. There is no need to infer semantics from application logs alone.

### 3. Local scheduling consumed less than 1.8% of its candidate bounds

All times below are descriptive observations from this single unloaded-host execution.

| diagnostic | n | mean ± SD | median | range | maximum bound utilization |
|---|---:|---:|---:|---:|---:|
| per-trial maximum send jitter | 36 | 0.214 ± 0.118 ms | 0.272 ms | 0.037–0.359 ms | 1.794% of 20 ms |
| negative-terminal guard jitter | 18 | 0.287 ± 0.048 ms | 0.289 ms | 0.130–0.338 ms | 1.691% of 20 ms |

The maximum send jitter was 0.358781 ms in `D58V3-B2-REQUEST-IN_BOUND-R1`. The maximum guard jitter was 0.338142 ms in `D58V3-B1-REQUEST-B_PLUS_ONE-R1`.

Negative terminals retained at least 19.661858 ms of their 20 ms terminal-dispatch allowance. This supports the local timing implementation on the tested host; it is not a production WCET certificate.

### 4. Accepted responses remained below the 30 ms candidate response bound

For 18 accepted trials, final-send to matching-response latency was:

- mean `11.507 ± 2.329 ms`;
- median `11.099 ms`;
- range `10.370–20.762 ms`;
- maximum utilization of the 30 ms candidate bound: 69.206%.

The maximum occurred in the first protocol trial, `D58V3-B0-REQUEST-IN_BOUND-R1`. Its PCAP packet times relative to the first request record were `0, 10.205, 10.401, 15.468 ms`; the next replicate was `0, 5.052, 5.214, 10.291 ms`. Excluding the first trial, the maximum accepted-response latency was 11.265305 ms.

This pattern is consistent with a first-path cold-start effect such as neighbor resolution, but ARP was not captured by the UDP filter, so that mechanism remains an inference rather than a proved cause. The observation does not violate the 30 ms bound, but future loaded-host and cold-start studies must retain the first trial rather than silently warm up the topology.

## Decision

Classification: **FORMAL V3 MATRIX PASS** for the tested parameter space.

The result authorizes writing the tested deterministic transport contract into the RDINP candidate protocol specification:

```text
maxAttempts = B + 1
actual initial failures <= B  -> RESPONSE_ACCEPTED by the response guard
actual initial failures = B+1 -> ASSUMPTION_BOUND_EXCEEDED by the terminal deadline
local timing overrun           -> LOCAL_SCHEDULER_OVERRUN, never a link diagnosis
```

## Claim boundary

Supported: exact B/B+1 behavior for `B={0,1,2}`, REQUEST and RESPONSE loss, three operational repetitions, one Ubuntu 18.04/Linux 5.4 host, fixed namespaces, configured 5 ms router egress delays, and the frozen local timing contract.

Not supported: arbitrary `B`, random or correlated radio channels beyond the injected initial burst, loaded-host WCET, multiple simultaneous negotiations, physical 6G PHY/MAC, resource-reservation correctness, signatures, crash recovery, Byzantine behavior or dynamic discovery.

The next scientific step is not another identical matrix. It is to bind this validated transport contract to the resource-aware negotiation state machine and then test resource feasibility plus terminal agreement under concurrent resource change.

