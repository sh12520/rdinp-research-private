# Day29 strict analysis report

## Question and unit

Can a three-replica promise/accept/learn decision-log contract preserve one RDINP bundle decision under partial replication, stale coordinators and one unavailable replica? The unit is one exact fault-matrix scenario.

## Exact results

- quorum-eligible scenarios: 40;
- expected-outcome failures: 0;
- single-decision invariant failures: 0;
- stale-epoch fencing failures: 0;
- all-three-replica repair successes: 40/40;
- no-quorum fail-closed failures: 0/3.

An interruption after promises but before any ACCEPT allows the recovery request value to be selected. Once any accepted value is observed by the replacement promise quorum, the replacement carries that value forward; quorum-accepted and partially learned COMMIT therefore cannot be replaced by ABORT.

## Decision

Retain promise/accept/learn and ballot fencing as the minimum replicated decision-log contract. A mirrored-write design without promises is not an acceptable substitute. Refuse progress when fewer than two replicas are available.

## Boundary

Counts are exact for the 43 declared scenarios; inferential statistics are not applicable. The Python controller serializes actions for reproducibility and does not implement production leader election, networking, reconfiguration, Byzantine tolerance or a deterministic time bound.
