# Day30 strict analysis report

## Question and unit

Do Day29's replicated-decision safety rules survive separate replica and coordinator processes over localhost RPC? The unit is one named scenario execution; 12 scenario classes were repeated 3 times for 36 executions.

## Functional results

- expected-outcome failures: 0/36;
- single-decision failures: 0/36;
- observed coordinator crash exits: 18/18;
- stale-coordinator fencing passes: 3/3;
- no-quorum rejection passes: 3/3.

The dynamic failure cases distinguish an unchosen single ACCEPT from a quorum-chosen value. When the sole accepting replica went offline, recovery safely selected ABORT. When COMMIT had two accepts and one acceptor went offline, the intersecting acceptor forced recovery to preserve COMMIT.

## Diagnostic timing

End-to-end scenario wall time had median 3391.43 ms and range 1373.02–5531.95 ms on this run. These values combine subprocess startup, polling, Windows scheduling, SQLite and localhost HTTP; they are not a recovery WCET and are not eligible for deterministic admission.

## Decision and boundary

Proceed to formal modeling and controlled timing decomposition. Keep quorum inheritance, idempotent same-ballot messages and stale-ballot fencing normative. The experiment does not establish behavior under real wireless delay/loss, arbitrary partitions, Byzantine nodes, disk corruption or membership changes.
