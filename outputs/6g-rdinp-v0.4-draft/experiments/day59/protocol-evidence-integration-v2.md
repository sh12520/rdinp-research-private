# Day59 evidence-to-protocol integration

Status: evidence-backed resource-semantics input for the next RDINP protocol revision.

## Evidence identity

- result archive: `rdinp-day59-resource-semantics-v2-result.tar.gz`;
- bytes: 39,235;
- SHA-256: `ed274d391d26950e17f8ce44c619dc2c77eb9e2525010230f469ca8267710b4f`;
- validation SHA-256: `0758c71d53f96a580778588362508930203160cb17175712b4f60c74468a068e`;
- evidence-tree SHA-256: `b29f6f1b10f7c8234d64ef0dadf2c9fac2072285f479c5bf59f1ca8ba8c8b482`;
- decision: `DAY59_RESOURCE_SEMANTICS_PASS`.

## Normative requirements supported by the experiment

An RDINP resource-aware negotiation profile SHALL:

1. bind every offer and commit to `negotiationId`, `resourceEpoch`, `resourceDigest`, `reservationId`, `fencingToken`, `decisionDigest` and `reservationUntil`;
2. perform feasibility checking and tentative reservation in one atomic transaction;
3. count tentative reservations when evaluating subsequent admission;
4. treat an identical `idempotencyKey` as a replay and return the already recorded decision without repeating a ledger side effect;
5. evaluate a request against the current epoch if the epoch changes before reservation;
6. preserve an already isolated reservation across a non-retroactive admission update until commit or bounded expiry;
7. require the commit to reproduce the offer's epoch, reservation, fencing token and digest;
8. produce exactly one terminal decision and make the client/resource-agent state and digest agree;
9. release all tentative allocation at terminal state;
10. fail closed when a resource-feasible result cannot be certified before the decision deadline.

## Supported scenario semantics

| condition | required result |
|---|---|
| stable epoch and component-wise feasible resource vector | `RESOURCE_COMMITTED` |
| stable epoch and infeasible vector | `RESOURCE_REJECTED / INSUFFICIENT_RESOURCES` |
| epoch changes before reservation and new epoch is infeasible | `RESOURCE_REJECTED / RESOURCE_EPOCH_CHANGED_INFEASIBLE` |
| non-retroactive admission epoch changes after atomic reservation | preserve reservation through `REVOKE_PENDING`, then accept a correctly bound in-window commit |

The post-reservation rule applies only when existing reservations remain protected by guaranteed capacity. A hard capacity failure that invalidates existing guarantees requires a separate recovery profile and is not authorized by this evidence.

## Evidence-backed invariants

```text
committed[r] + tentative[r] <= protectedCapacity[r]
intentEffectCount(negotiationId) <= 1
commitEffectCount(negotiationId) <= 1
terminalCount(negotiationId) = 1
clientDecisionDigest = resourceAgentDecisionDigest
terminalAt <= decisionDeadline
terminal => tentative[r] = 0
```

## Next composition experiment

The next matrix SHALL keep Day58 transport and Day59 resource semantics unchanged and cross only:

```text
epochChangePosition = {BEFORE_RESERVE, AFTER_RESERVE}
B                   = {0,1,2}
lossDirection       = {REQUEST, RESPONSE}
contractCase        = {IN_BOUND, B_PLUS_ONE}
replicate           = {1,2,3}
total               = 72 trials
```

The composition oracle must additionally require that a B+1 termination releases any tentative reservation exactly once and that response loss never changes a committed/rejected decision on replay.

## Claim boundary

Day59 establishes exact mechanism behavior for four deterministic resource scenarios on one host with fixed five-millisecond one-way delay and no injected loss. It does not establish success probability, heterogeneous-host portability, cryptographic authenticity, multi-resource-agent atomicity, hard capacity-loss recovery or dynamic discovery.
