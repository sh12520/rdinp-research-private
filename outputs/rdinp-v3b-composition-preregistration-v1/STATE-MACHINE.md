# Resource negotiation state machine

## Resource-owner states

```text
AVAILABLE
  ├─ invalid clock / infeasible / stale epoch ───────────> REJECTED
  └─ valid INTENT and feasible demand ───────────────────> RESERVED

RESERVED
  ├─ valid idempotent COMMIT before lease cutoff ────────> CONFIRMED
  ├─ lease expires / assumption failure cleanup ─────────> EXPIRED
  └─ duplicate INTENT/COMMIT ─────────────────────────────> replay prior receipt

CONFIRMED
  └─ bounded experimental lease expires without renewal ─> EXPIRED
```

No transition returns to `AVAILABLE` within a trial. Each trial uses a fresh
resource identity, so terminal evidence remains unambiguous.

## Client terminal states

- `RESOURCE_COMMITTED`
- `RESOURCE_REJECTED`
- `CLOCK_BOUND_REJECTED`
- `ASSUMPTION_BOUND_EXCEEDED`

For in-bound and clock-rejection scenarios, the client and server decision
digests must match. For registered out-of-bound traces, the client must terminate
but no agreement claim is made. Temporary server effects must still satisfy the
release-deadline invariant.

## Safety invariants

1. `RESOURCE_COMMITTED` implies a durable `CONFIRMED` record with the same
   logical request, demand, epoch, lease token and decision digest.
2. Invalid clock evidence cannot create `RESERVED` or `CONFIRMED`.
3. One logical operation produces at most one durable semantic effect across all
   transport attempts.
4. `COMMIT` must occur strictly before the server-local lease cutoff.
5. A stale epoch can reject before reservation; a reservation obtained before an
   epoch change fences later competitors and may still commit.
6. All temporary effects in assumption-exceeded trials are `EXPIRED` by 7000 ms.

