# Day28 figure catalog

## figure-01-blocking-by-case.svg
- Purpose: locate classic 2PC cases that remain PREPARED at the guard.
- Data: exact count over 256 Profiles per case and method; bars are proportions, no error bars.
- Observation: coordinator-crash paths block classic 2PC; DB-C2PC does not within its Profile.
- Implication: bounded recovery must be part of admission, not an operational afterthought.

## figure-02-durable-conflict-by-case.svg
- Purpose: expose conflicts created by unilateral timeout abort after a durable COMMIT.
- Data: same finite domain.
- Observation: timeout abort terminates but can contradict the durable log; termination alone is not correctness.
- Implication: participants require a decision/abort certificate.

## figure-03-certified-verdict-by-case.svg
- Purpose: verify the DB-C2PC executable predicates across every boundary class.
- Data: exact 256 Profile executions per class.
- Observation: all expected outcomes pass; outside-Profile cases fail closed.
- Implication: proceed to crash-injected persistent implementation, without broadening the claim.

## figure-04-decision-bound-profile-space.svg
- Purpose: show how bounded recovery is added to the security-inclusive message path.
- Data: 256 Profile definitions.
- Observation: `C_recovery` shifts the admissible decision budget directly.
- Implication: recovery time must enter Profile calibration and deadline admission.
