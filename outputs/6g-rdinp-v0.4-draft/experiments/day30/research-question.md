# Day30 research question lock

## Question

When three decision replicas and coordinator/recovery actors run as separate OS processes over localhost HTTP RPC, do Day29's single-decision, carry-forward, quorum and stale-epoch properties survive actual process exits, replica restarts, duplicate messages, reordered LEARN, and a change in which replica is unavailable?

## Primary unit and pass gates

The primary unit is one named fault scenario, not an individual RPC. A scenario passes only if:

1. at most one final decision certificate digest is learned or quorum-accepted;
2. a quorum-accepted COMMIT is never replaced by recovery ABORT;
3. a one-replica partial ACCEPT may be abandoned only when that replica is unavailable and the value was never chosen;
4. a stale coordinator cannot obtain an ACCEPT quorum after recovery obtains a higher promise quorum;
5. duplicate and reordered RPCs do not create a second decision;
6. fewer than two reachable replicas fail closed.

## Method and boundary

Three `HTTPServer` processes each own one SQLite database. Coordinator and recovery runs are separate Python processes. Selected workers self-exit with `os._exit` immediately after durable phase markers. The controller may terminate/restart replica processes while retaining database files.

This is localhost functional fault injection. Wall-clock measurements are diagnostic empirical values only: they include Windows scheduling and process startup and are not `C_recovery` WCET evidence. Arbitrary network partitions, Byzantine behavior, disk corruption, membership changes and production consensus performance remain out of scope.
