# Day29 three-replica fault model

## Replica and quorum assumptions

- replica set is fixed to `r1,r2,r3` for one experiment epoch;
- quorum size is two;
- at most one replica is crash-unavailable while progress is required;
- every replica persists promises, accepted values and learned decisions before acknowledging;
- ballot numbers are totally ordered and unique within the modeled cluster;
- authenticated decision certificates are supplied by the DB-C2PC layer.

## Injection points

| ID | Injection point | Durable state that may remain | Required recovery behavior |
|---|---|---|---|
| F0 | no fault | quorum ACCEPTED and all reachable LEARNED | return the same certificate |
| F1 | after promise quorum | higher promised ballot only | replacement may choose a valid new value |
| F2 | after one ACCEPT | one accepted value, not chosen | replacement carries it forward if observed as highest accepted |
| F3 | after two ACCEPTs | value is already chosen, possibly not learned | replacement must preserve it |
| F4 | after one LEARN | quorum accepted, partial learned dissemination | replay and repair the same decision |
| F5 | one replica unavailable throughout | two-replica quorum | safety and progress remain available |
| F6 | two replicas unavailable | no quorum | fail closed with `DECISION_LOG_QUORUM_UNAVAILABLE` |
| F7 | old coordinator resumes after new promise quorum | stale ballot | fail with `COORDINATOR_EPOCH_FENCED` |

## Deliberately excluded

Arbitrary partitions, two simultaneous replica losses, Byzantine certificates, disk corruption, membership changes, quorum lease timing, and performance/WCET claims are not covered. Those exclusions are protocol admission conditions, not implementation details to hide.
