# V3-B preregistration

## Frozen matrix

The matrix contains 12 scenarios with exactly three repetitions each. Trial
order, identities, loss attempts, expected terminal states and resource effects
are frozen in `v3b-plan.json`.

Expected terminal distribution:

- 15 `RESOURCE_COMMITTED`
- 6 `RESOURCE_REJECTED`
- 6 `CLOCK_BOUND_REJECTED`
- 9 `ASSUMPTION_BOUND_EXCEEDED`

Expected resource state at the 7000 ms release deadline:

- 15 `CONFIRMED`
- 6 `REJECTED`
- 9 `AVAILABLE`
- 6 `EXPIRED`

## Pass rule

A future confirmatory run passes only if:

1. the V3-B0 certificate is formally qualified, fresh and bound to the same
   run/plan/boot identities;
2. all 36 trials exist exactly once at every required evidence layer;
3. every required gate equals its expected count and `errors=[]`;
4. all 27 agreement-required trials have identical client/server decision
   digests;
5. all 36 trials terminate before 6000 ms;
6. all temporary states satisfy the 7000 ms release deadline;
7. every kernel fault and packet record matches the frozen plan;
8. all SQLite integrity checks return `ok`;
9. the source, evidence and result archives are self-contained and hash-verified.

Any failed gate invalidates the run. Failed evidence is preserved. No trial or
matrix may be retried in place.

## Run selection

At most three fresh full attempts may be authorized. The first full attempt that
passes infrastructure eligibility and instrument fidelity is the only
confirmatory run. Later attempts must not be executed once one eligible run
exists.

## Prohibited post-hoc changes

After formal execution begins, do not change clock profile, deadline, lease,
attempt budget, fault pattern, scenario order, expected count, state semantics,
validator or archive membership.

