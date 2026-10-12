# Bidirectional single-exchange time-budget candidate — v1

Status: parameterized local arithmetic candidate only. It adds no production
profile, schema, enum, implementation, or host qualification.

For a request/response exchange with consecutive-loss bounds `Bq` and `Br`,
use the worst-case attempt count `(Bq+1)(Br+1)` unless trustworthy directional
loss-run counters `(q0,r0)` are carried into the operation. If they are
explicitly available, the tight discrete model gives
`(Bq-q0+1)+(Br-r0)(Bq+1)`.

The timing candidate assumes fixed stop-and-wait attempts. `RTO` is the
per-attempt timeout, `D` is an upper bound on dispatch delay added to each
retry transition, `Rmax` is a bound from actual request send to the agreed
response-completion endpoint, `Q` is any additional completion reserve, and
`deadline` is immutable and measured from the first request send. The candidate
requires all of:

```text
maxAttempts >= Amin
Rmax + Q < RTO                    # for a retrying profile
(Amin - 1) × (RTO + D) + Rmax + Q < deadline
```

All comparisons are integer-nanosecond and strict at the deadline boundary.
The checker keeps attempt-count sufficiency, per-attempt response timeliness,
and operation-deadline feasibility as separate gates. It rejects equality at
either strict boundary.

The included `Bq=Br=2`, `A=9`, `RTO=80 ms`, `D=100 us`, `Rmax=70 ms`, `Q=0`,
`deadline=720 ms` vector is illustrative arithmetic only: its guard is 710.8
ms and arithmetic slack is 9.2 ms. None of those values is asserted as a
measured or defensible hard bound for any host or wireless deployment.

Scope exclusions: network delay/jitter evidence, server processing, retries
with late/reordered responses, duplicates, concurrent operations, multi-stage
resource reservation/lease/COMMIT/ACK composition, clock correctness, and
peer agreement outside the stated channel assumptions. The result is not a
full V0.5 or four-phase negotiation deadline guarantee. Preserve the V0.4
one-direction Day60 claim only within its registered scope.
