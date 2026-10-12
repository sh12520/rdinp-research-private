# Day 23 verification appendix

## Analysis type

This is deterministic finite-domain verification. Profile-case combinations are not a sample from a population, so p-values, confidence intervals and stochastic effect sizes are not applicable. The complete finite-domain counts are the evidence.

## Parameter grid

| Parameter | Values |
|---|---|
| B | [0, 1, 2, 3] |
| R (ms) | [5, 20, 50] |
| D (ms) | [5, 25, 100] |
| P (ms) | [0, 10, 40] |
| ε (ms) | [0, 1, 5] |

## Verification predicates

- In-bound: `withinAssumptions=1 ∧ successClaim=1 ∧ terminalTimeMs≤H_X`.
- Short guard: `guardMs=H_X−1 ∧ admitted=0 ∧ outcome=REJECTED_BEFORE_SEND`.
- Assumption violation: `withinAssumptions=0 ∧ successClaim=0 ∧ outcome=TERMINATED_AT_GUARD`.
- Universal deadline condition: `deadlineViolation=0`.
- False-success count outside assumptions: zero.

## Completeness boundary

The script enumerates the full declared grid and records every case in `case-results.csv`. Generalization beyond the grid rests on the algebraic monotonicity of addition and must ultimately be stated as a theorem or checked with a symbolic method; it must not be presented as statistical inference.
