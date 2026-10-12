# Day29 research question lock

## Question

Under a three-replica, majority-available decision-log model with at most one crash-unavailable replica, can RDINP preserve one bundle decision across leader replacement, partial accept, and partial certificate dissemination while fencing stale coordinator epochs?

## Falsifiable safety predicates

1. no transaction has two different CHOSEN decision digests;
2. a decision is CHOSEN only after acceptance by at least two of three replicas;
3. a replacement coordinator must carry forward the highest-ballot accepted value returned by a promise quorum;
4. an old coordinator ballot cannot obtain a new accept quorum after a higher ballot has obtained promises;
5. a previously chosen COMMIT cannot be replaced by recovery ABORT;
6. with two unavailable replicas, the service refuses progress rather than claiming a decision.

## Method

- executable single-decree quorum model backed by three independent SQLite files;
- deterministic fault injection after promise, after one/quorum accepts, and during learn dissemination;
- restart and stale-epoch regression tests;
- finite fault matrix with exact counts, not probabilistic inference.

## Claim boundary

The model implements the minimal promise/accept/learn contract needed by RDINP; it is not a production Raft/Paxos library. Process scheduling is serialized only to make fault traces reproducible. Network partitions, Byzantine replicas, disk corruption, reconfiguration, and WCET are outside this day's claim.
