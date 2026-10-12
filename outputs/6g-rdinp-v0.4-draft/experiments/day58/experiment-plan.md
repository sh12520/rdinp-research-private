# Day58 preregistered kernel experiment plan

## Fixed environment

- topology: Day57 V4 `rdinp-c -> rdinp-r -> rdinp-s`;
- one-way qdisc delay: 5 ms on both router egress interfaces;
- MTU: 1500 bytes;
- server UDP port: 47000;
- unique client source port per trial: 47100–47999;
- capture: router namespace, `tcpdump --immediate-mode -i any -U`;
- capture stop: Day57 V4 bounded drain before SIGINT;
- loss mechanism: `iptables connbytes`, never random loss.

The imported Day57 baseline is frozen as the prerequisite: 5/5 evidence, four captured packets, zero capture drops and 10.323175 ms observed RTT.

## Candidate timing contract

This is a preregistered calibration contract, not yet a certified production bound.

| term | value | meaning |
|---|---:|---|
| `R` | 50 ms | absolute retry-release interval |
| `S` | 30 ms | final-send to socket-readable matching response candidate bound |
| `JSend` | 20 ms | release-to-send dispatch diagnostic bound |
| `JRecv` | 20 ms | receive-dispatch allowance included in the response guard; not separately identified by this single-thread probe |
| `JGuard` | 20 ms | response-guard release to negative terminal diagnostic bound |

Formulas:

```text
responseGuard = B*R + JSend + S + JRecv
terminalDeadline = responseGuard + JGuard
maxAttempts = B + 1
```

All retries are released from one `t0` at `t0+iR`; a response matching any released attempt may terminate the trial once. No send is permitted after `responseGuard` or after any terminal event.

## Fully crossed matrix

```text
B              = {0,1,2}
direction      = {REQUEST,RESPONSE}
contractCase   = {IN_BOUND,B_PLUS_ONE}
replicate      = {1,2,3}
total          = 3*2*2*3 = 36 trials
```

- `IN_BOUND`: configure exactly `B` drops; the response for attempt `B+1` must be accepted.
- `B_PLUS_ONE`: configure exactly `B+1` drops; exactly `B+1` attempts must be sent, followed by `ASSUMPTION_BOUND_EXCEEDED` unless a local scheduler bound fails first.
- Request-direction loss occurs before the server and must yield no server echo for dropped attempts.
- Response-direction loss occurs after server processing; the stateless Day58 echo server may log each request, but the client must accept at most one response.

Trial order is fixed lexicographically by `B`, direction, contract case and replicate. This is a deterministic mechanism verification, not randomized population sampling.

## Per-trial evidence

Every trial must use a new trial ID and source port and produce:

1. client JSONL schedule, sends, response observations and terminal event;
2. server JSONL ready and echo events;
3. router PCAP containing the trial ID;
4. `iptables -nvxL RDINP_D58_FAULT` counters;
5. `conntrack -L -p udp` record when present;
6. `tc -s qdisc` output for both egresses;
7. machine-readable validation result.

The runner must reject a nonempty output directory before network mutation. A failed trial is preserved and stops the matrix; it is never silently overwritten or automatically rerun.

## Predeclared outcome oracle

An `IN_BOUND` trial passes only if all conditions hold:

- terminal outcome is `RESPONSE_ACCEPTED`;
- attempts sent and accepted response attempt both equal `B+1`;
- no send occurs after the terminal event or response guard;
- the fault-rule counter equals `B`;
- PCAP contains the trial ID and at least one packet record;
- measured send and guard dispatch diagnostics remain within their candidate bounds; `JRecv` remains an explicit guard allowance rather than an isolated measurement.

A `B_PLUS_ONE` trial passes only if all conditions hold:

- terminal outcome is `ASSUMPTION_BOUND_EXCEEDED`;
- attempts sent equal `B+1` and accepted response count is zero;
- no send occurs after the terminal event or response guard;
- the fault-rule counter equals `B+1`;
- PCAP contains the trial ID and at least one packet record;
- measured send and guard dispatch diagnostics remain within their candidate bounds; `JRecv` remains an explicit guard allowance rather than an isolated measurement.

`LOCAL_SCHEDULER_OVERRUN`, capture failure, rule-count mismatch, missing identity, extra attempt or unexpected response is not coerced into either semantic pass class. It blocks the corresponding claim and retains raw evidence.

## Aggregate gates

- semantic oracle: 36/36;
- exact attempt count: 36/36;
- exact fault activation: 36/36;
- cross-layer identity: 36/36;
- capture validity: 36/36;
- local timing diagnostics: 36/36.

Only all six gates passing permits the statement that this Ubuntu kernel setup reproduces the preregistered B/B+1 UDP boundary for the tested parameter set. It does not establish arbitrary-B, arbitrary-load, production-WCET or physical-6G guarantees.
