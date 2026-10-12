# Day60 transport-resource composition freeze

## Scope

Day60 composes exactly two mechanisms already isolated by earlier experiments:

- Day58 v3: bounded initial-burst UDP loss with `B/B+1` deterministic termination;
- Day59 v2: resource feasibility, atomic reservation, resource epochs and idempotent replay.

Signatures, dynamic discovery, mobility handover and multiple independent resource agents remain out of scope. This prevents a failed run from having more than one new causal interaction.

## Frozen matrix

The Cartesian matrix is:

```text
B                     = {0, 1, 2}
epochChangePosition   = {BEFORE_RESERVE, AFTER_RESERVE}
lossDirection         = {REQUEST, RESPONSE}
contractCase          = {IN_BOUND, B_PLUS_ONE}
replicate             = {1, 2, 3}
```

Total trials: `3 * 2 * 2 * 2 * 3 = 72`.

For every trial, `maxAttempts = A = B + 1`. `IN_BOUND` injects `N = B` initial consecutive losses; `B_PLUS_ONE` injects `N = B + 1`. The calibrated Day58 `xt_limit` one-token-per-hour initial-burst mechanism is the only authorized injector.

## Frozen resource model

The requested atomic vector is `(cpuMilli=3000, bandwidthKbps=12000)`.

- epoch 1 admission capacity: `(4000, 20000)`, feasible;
- epoch 2 admission capacity: `(2000, 10000)`, infeasible;
- `BEFORE_RESERVE`: epoch 2 is installed before the server handles an intent;
- `AFTER_RESERVE`: epoch 2 is installed only after the first successful atomic reservation.

An epoch-1 reservation remains protected from the epoch-2 admission reduction until it is committed or its bounded lease expires. New requests are evaluated against the current epoch.

## Frozen timing contract

```text
retryInterval R       = 50 ms
serverProcessing S    = 30 ms
sendJitter Jsend      = 20 ms
receiveJitter Jrecv   = 20 ms
terminalGuard Jguard  = 20 ms
responseGuard(B)      = B*R + Jsend + S + Jrecv = 70 + 50B ms
terminalDeadline(B)   = responseGuard + Jguard  = 90 + 50B ms
```

These are mechanism bounds, not estimates fitted after observation.

## Semantic oracle

| Contract | Epoch position | Loss direction | Client terminal | Required resource effect |
|---|---|---|---|---|
| IN_BOUND | BEFORE_RESERVE | either | RESOURCE_REJECTED | reject once; no reservation |
| IN_BOUND | AFTER_RESERVE | either | RESOURCE_COMMITTED | reserve once; epoch transition; commit once |
| B_PLUS_ONE | either | REQUEST | ASSUMPTION_BOUND_EXCEEDED | none; server may be unaware |
| B_PLUS_ONE | BEFORE_RESERVE | RESPONSE | ASSUMPTION_BOUND_EXCEEDED | reject once; no reservation |
| B_PLUS_ONE | AFTER_RESERVE | RESPONSE | ASSUMPTION_BOUND_EXCEEDED | reserve once; expire/release once; never commit |

The in-bound path deliberately replays the successful INTENT once with the same identity and requires the same cached response. The committed path sends the original COMMIT plus one duplicate and requires the same terminal receipt with a single commit side effect.

The `REQUEST + B_PLUS_ONE` path is deliberately not assigned a fictitious server agreement obligation: all requests are dropped before the server, so the server cannot know that a negotiation existed. The required claim is local deterministic fail-closed termination plus zero resource side effects.

## Exact packet oracle

On the router's Linux `any` capture, a forwarded UDP datagram produces two records and a router-dropped datagram produces one.

| Contract | Epoch position | Direction | Expected records |
|---|---|---|---:|
| IN_BOUND | BEFORE_RESERVE | REQUEST | `B + 8` |
| IN_BOUND | BEFORE_RESERVE | RESPONSE | `3B + 8` |
| IN_BOUND | AFTER_RESERVE | REQUEST | `B + 16` |
| IN_BOUND | AFTER_RESERVE | RESPONSE | `3B + 16` |
| B_PLUS_ONE | either | REQUEST | `B + 1` |
| B_PLUS_ONE | either | RESPONSE | `3(B + 1)` |

The aggregate oracle is `648` records: `168` for `B=0`, `216` for `B=1`, and `264` for `B=2`.

## Hypotheses and rejection rules

- H1 — **resource safety**: no trial exceeds vector capacity and no B+1 trial commits resources.
- H2 — **in-bound determinism**: all 36 in-bound trials match the semantic oracle and terminal deadline.
- H3 — **fail-closed breach**: all 36 B+1 trials terminate locally as `ASSUMPTION_BOUND_EXCEEDED`; tentative and committed residue are both zero.
- H4 — **exactly-once idempotency**: duplicate INTENT/COMMIT messages change no resource side effect or terminal digest.
- H5 — **cross-layer identity**: trial, negotiation, request, reservation and resource-epoch identities join across application logs, counters and PCAP.
- H6 — **wire oracle**: every trial and the aggregate equal the frozen packet formula; kernel capture drops are zero.
- H7 — **bounded agreement**: terminal agreement is required only for in-bound trials. Assumption-breach trials cannot be used to claim global agreement.

Any mismatch rejects the corresponding hypothesis. No failed trial may be silently excluded, retried or replaced.

## Phase gates

1. Phase A (this artifact): 72-row matrix, semantic oracle and packet oracle pass deterministic regression.
2. Phase B1: execute a deterministic application/resource reference runtime without changing any Phase-A expected field.
3. Phase B2: bind the same state machine to UDP, namespaces, the calibrated injector and tcpdump.
4. Phase C: local compatibility and negative tests; produce a manifest-frozen server package.
5. Phase D: one privileged server matrix run.
6. Phase E: ordinary-user validation, immutable evidence archive and strict offline analysis.
