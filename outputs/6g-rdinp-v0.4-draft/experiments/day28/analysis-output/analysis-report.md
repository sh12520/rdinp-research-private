# Day28 strict analysis report

## Question and unit

Can deadline-certified recovery remove classic 2PC blocking without introducing timeout-abort inconsistency? The unit is one exact `(Profile, boundary case, method)` execution; the study enumerates 256 Profiles × 14 cases × 3 methods = 10,752 executions.

## Exact finite-domain results

| Method | Executions | Blocked at guard | Agreement violations | Durable-decision conflicts | False commits |
|---|---:|---:|---:|---:|---:|
| classic-2pc | 3,584 | 3,072 | 0 | 0 | 0 |
| local-timeout-abort | 3,584 | 0 | 256 | 2,560 | 0 |
| RDINP-DB-C2PC | 3,584 | 0 | 0 | 0 | 0 |

DB-C2PC verification failures across all Profiles: 0. Cases exceeding a declared assumption terminate as `RECOVERY_REQUIRED`, and an `H-1 ms` budget rejects before PREPARE.

## Decision

Use DB-C2PC only when a linearizable durable decision log and bounded recovery authority are available. Do not add unilateral participant timeout-abort to ordinary 2PC. If recovery cannot be bounded, deterministic admission must be refused rather than advertised.

## Evidence boundary

This is exhaustive finite-model evidence, not a sampled population; p-values and confidence intervals are not applicable. It does not prove behavior under arbitrary partitions, Byzantine authorities, or a non-linearizable decision store.
