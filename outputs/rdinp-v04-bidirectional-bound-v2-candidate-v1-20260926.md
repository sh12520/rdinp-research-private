# Bidirectional retry-bound candidate v2: initial-state-tight bound

Status: non-binding local mathematical candidate. It does not alter the V0.4
erratum, Day60 evidence, production protocol, or any qualification claim.

The retained v1 checker established the worst-case minimum request-send budget
`(Bq+1)(Br+1)` and checked that this upper bound survives every legal initial
loss-run counter state. This v2 candidate tightens the count when a future
profile explicitly carries the current directional run counters into an
operation. Let `q0` and `r0` be the current consecutive-loss counts immediately
before the next request and response, with `0 <= q0 <= Bq` and `0 <= r0 <= Br`.
The state-specific candidate minimum is:

```text
Amin(q0,r0) = (Bq - q0 + 1) + (Br - r0) × (Bq + 1)
```

Intuition: at most `Bq-q0` further requests can be lost before one request is
delivered; each still-allowable response loss after that needs at most a full
`Bq+1` request group. Starting from zero counters gives the global worst case,
which reduces to `(Bq+1)(Br+1)`. A profile that does not carry verified
counters across operation boundaries must use the global bound, not assume a
favorable `(q0,r0)`.

The checker imports the retained `check_rdinp_bidirectional_retry_bound.py`
without editing it. Tests exhaustively compare the closed form with the finite
transition system for all `Bq,Br` from 0 through 5 and every legal initial
counter pair: one below the candidate minimum has at least one legal failure
trace, and exactly the candidate minimum has none. This is 441 initial states.

Assumptions and exclusions remain identical in substance to the erratum:
each delivered request must produce exactly one response; the model does not
cover packet reordering/duplication, timing bounds, response processing,
resource effects, or a multi-message negotiation. No hard `D`/`Rmax` bound or
real host/network qualification is introduced.
