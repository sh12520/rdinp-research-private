# RDINP Day60 kernel composition v2

This package is the formal Linux-kernel experiment for the Day60 composition
candidate. It combines the already validated Day58 bounded-loss transport with
the Day59 durable resource semantics. The application source is byte-identical
to the 72/72 server UDP/SQLite diagnostic run; this package changes only the
network path and evidence collection.

Version 2 changes only the Python 3.6 preflight test invocation: each unittest
file is executed directly rather than passed to `unittest` as a `./` module
name. Protocol, runtime, matrix, injector and validator semantics are unchanged.

## Scientific question

Under 5 ms per-router-egress delay, an initial burst loss bound `B in {0,1,2}`,
and one resource-epoch change, can two agents finish within a registered
deadline with exactly one of these safe outcomes?

- `RESOURCE_COMMITTED`: both sides bind the same decision digest and the
  durable ledger confirms one commit effect.
- `RESOURCE_REJECTED`: the epoch change makes a new reservation infeasible and
  the ledger records one reject effect.
- `ASSUMPTION_BOUND_EXCEEDED`: a `B+1` burst prevents confirmation; the client
  makes no acceptance claim, while every tentative reservation expires before
  the registered release deadline.

The experiment does not claim arbitrary-loss consensus, availability under an
unbounded adversary, or production 6G performance.

## Frozen design

- 72 trials: `3 B x 2 epoch positions x 2 loss directions x 2 contract cases x 3 repetitions`.
- Contract cases: `IN_BOUND` injects exactly `B` drops; `B_PLUS_ONE` injects
  exactly `B+1` drops.
- Three namespaces: `rdinp60-c`, `rdinp60-r`, `rdinp60-s`.
- Router egress delay: 5 ms on both `d60-rc` and `d60-rs`.
- Injector: calibrated `xt_limit` initial-burst drop with a fresh client port and
  deleted conntrack tuple per trial.
- Capture: router namespace, Linux cooked capture, immediate mode, exact `-c`
  target. The preregistered aggregate is exactly 648 PCAP records.
- Resource state: SQLite `synchronous=FULL`, idempotency receipts, digest-bound
  commit, epoch fencing, lease expiry and fail-closed replay behavior.
- Timing candidate: 300/350/400 ms terminal deadline for `B=0/1/2`; tentative
  resources release by 230/280/330 ms.

`candidate-plan.json` is the executable preregistration. `matrix-plan.json` is
the original Day60 factorial plan. `study-manifest.json` authenticates every
source file in the deployment archive.

## Evidence and validation

Every trial must produce metadata, client/server JSON, SQLite ledger, runtime
exit codes, exact PCAP, tcpdump counters, iptables counters, tc state,
conntrack state and stdout/observation logs. The validator independently checks:

- plan identity and exact 72-trial coverage;
- terminal state, reason, attempt count and deadline;
- one-effect resource transitions, zero orphan tentative resources, commit
  before lease, and release before the registered release deadline;
- decision-digest agreement and durable idempotency receipts;
- SQLite integrity and equality between the database and server snapshot;
- exact server operation sequence;
- every captured message's trial/version/IP/UDP-port identity;
- exact directional `INTENT`/`COMMIT` wire shape, exact per-trial and aggregate
  PCAP count, capture counters, loss counter, and both netem egresses.

No protocol claim is made when any gate fails. Do not rerun a failed matrix in
place; preserve and archive it first.

See `SERVER-RUNBOOK.md` for the only authorized execution sequence.
