# Day30 multiprocess scenario matrix

| ID | Scenario | Expected final outcome |
|---|---|---|
| P01 | no fault, COMMIT | COMMIT learned by all replicas |
| P02 | coordinator exits after PROMISE | recovery ABORT |
| P03 | coordinator exits after one ACCEPT; same replicas remain | carry forward COMMIT |
| P04 | coordinator exits after ACCEPT quorum, before LEARN | carry forward COMMIT |
| P05 | coordinator exits after one LEARN | replay COMMIT and repair |
| P06 | r1 accepts alone, then r1 becomes unavailable | recovery may choose ABORT because COMMIT was not chosen |
| P07 | r1/r2 accept COMMIT, then r1 becomes unavailable | r2 intersects recovery quorum; preserve COMMIT |
| P08 | old coordinator pauses after PROMISE; recovery obtains higher ballot | old coordinator is fenced |
| P09 | duplicate PROMISE, ACCEPT and LEARN RPC | idempotent COMMIT |
| P10 | valid LEARN proof reaches a replica before its local ACCEPT | replica learns the already quorum-chosen COMMIT |
| P11 | one replica is stopped and restarted with its SQLite file | recovery repairs it to COMMIT |
| P12 | only one replica remains reachable | `DECISION_LOG_QUORUM_UNAVAILABLE` |

Each scenario is repeated with independent transaction IDs. Timing summaries are exploratory and must not be used as deterministic bounds.
