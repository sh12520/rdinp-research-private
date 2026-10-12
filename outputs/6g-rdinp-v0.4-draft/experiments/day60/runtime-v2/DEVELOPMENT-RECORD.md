# Day60 B2 development record — 2026-09-19

Status: UDP endpoints and SQLite persistence implemented. Candidate timing
contract requires host qualification. Formal kernel deployment is not ready.

## Correction to earlier claims

The 72/72 B1 reference result checks its programmed state transitions. It does
not measure timing and does not independently prove agreement or deadlines.
The previous plan's deadline omitted three sequential exchanges. The original
matrix remains byte-for-byte unchanged (SHA-256
`3783d1b40c5a34f037a7f060d8331b3d0481a85f12dccf06215a2174bce3bfd2`).
`candidate-plan.json` records the revised timing and the more precise
no-response reason. The 72 factors and 648 predicted router records are retained.

## Implemented behavior

The client uses absolute initial retry slots and per-stage response limits.
The server commits state, idempotency fingerprints, cached receipts and resource
side effects in SQLite transactions with `synchronous=FULL`. Replay receipts
survive reopening the database. Conflicting requests and stale or misbound
COMMITs are rejected. Expired reservations are released once. Server input
configuration does not include expected terminal outcomes or loss case.

Twelve unit tests pass, including database reopening, conflicting replay,
tampered COMMIT binding, expiry boundary, zero-write replay, and the old timing
counterexamples.

## Local real-UDP development runs

These are Windows loopback development tests, not Linux kernel experiments.
Each run has its own directory; no previous evidence was overwritten.

| Run | Result | Finding |
|---|---|---|
| run1 | incomplete | Windows rejects `select([], [], [], timeout)`; replaced with bounded sleep |
| run2 | 71/72 valid; relay weight 648 | redundant durable audit on COMMIT replay introduced an unnecessary write |
| run3 | 71/72 valid; relay weight 644 | original COMMIT service exceeded the declared stage budget |

Run2 failure: `D60-COMP-B0-AFTER_RESERVE-REQUEST-IN_BOUND-R1`.
COMMIT replay was sent at 92.165 ms, received by the server at 108.153 ms,
and answered at 151.011 ms. The client ended at 169.630 ms without confirming
the replay. Cached replies now cause zero SQLite writes; a regression checks
`total_changes` for both INTENT and COMMIT replay.

Run3 failure: `D60-COMP-B1-AFTER_RESERVE-RESPONSE-IN_BOUND-R2`.
The client sent COMMIT at 122.295 ms. The server received it at 139.794 ms and
sent its response at 220.797 ms (about 81.003 ms service). The client ended at
201.123 ms with `UNCONFIRMED_OR_LOCAL_FAILURE`. Server state was committed;
client rejection would have been incorrect. A relay error was also detected
afterward, but its original exception text was not persisted in that version;
the precise relay error is therefore unknown. The diagnostic now records it.

Run3 terminal distribution: 17 committed, 18 rejected, 36 assumption-bound
exceeded, 1 unconfirmed/local failure. Max client elapsed time was 266.0148 ms;
max initial send jitter was 15.419701 ms. The run's `valid` is false even though
its overall deadline values were not exceeded: per-stage confirmation and wire
sequence failed in one row. No packet capture was performed.

The read-only reporting update following run3 adds explicit failure reasons,
source hashes and candidate-plan identity. It does not change endpoint behavior
or relax any timeout. It has not been used to replace run3 evidence.

## Next gate

Run the ordinary-user Linux diagnostic once on the existing server. It needs
neither sudo nor network namespaces. Its purpose is to test whether the declared
application exchange/expiry bounds are feasible on the intended host. If a row
fails, retain its logs and report the full summary. Do not increase deadlines
after observing failure or repeatedly rerun to obtain a passing sample.

After that host gate, remaining work is the independent-process kernel harness,
uncapped capture completion/draining, per-datagram cross-layer validation,
namespace cleanup ownership and an immutable manifest for the formal matrix.
