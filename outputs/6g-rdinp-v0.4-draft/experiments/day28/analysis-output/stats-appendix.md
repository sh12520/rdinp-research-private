# Day28 evidence appendix

The analysis enumerates the declared finite domain completely. Counts are exact for that domain, so no inferential test, sampling interval, effect-size estimator or multiple-comparison correction is reported. The result must not be generalized as a probability of failure in real deployments.

Primary verification predicates for DB-C2PC:

1. every within-Profile admitted execution reaches one certified COMMIT or ABORT by the guard;
2. `H-1 ms` rejects before PREPARE;
3. assumption violations or invalid certificates produce no false commit and enter `RECOVERY_REQUIRED`;
4. no two participant decisions disagree with the linearized durable decision.
