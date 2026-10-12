# V0.5 lease-expiry scheduler budget candidate (local-only)

Status: **candidate arithmetic check; not a scheduler implementation, timer guarantee, or resource qualification**.

This note isolates one open obligation in the V0.5 resource ledger: it releases expired reservations only when `expire_due()` or another message path is invoked, so it does not establish a bounded cleanup time. The existing plan already supplies `resourceLeaseMs`, `resourceReleaseBudgetMs`, and their relative deadline. This candidate checks whether separately declared implementation bounds could fit that budget without changing the phase-plan schema, message enums, or production interfaces.

Let `t_a` be the server-local monotonic lease anchor, sampled no later than the tentative reservation becomes externally visible or held; `L` is the planned lease duration, `G` the release budget, `J` a declared upper bound from lease expiry until the cleanup transaction begins, and `X` a declared upper bound for the authoritative release transaction to complete. The necessary arithmetic condition for this model is:

```text
leaseExpiry = t_a + L
releaseDeadline = t_a + L + G
worstReleaseCompletion = t_a + L + J + X
J + X <= G
```

`J` must include polling phase, scheduler/run-queue delay, worker wake-up/restart delay, and all other delay before cleanup starts. If process outage or recovery has no finite upper bound, `J` is unavailable and the deterministic release claim remains open. `X` must cover the release linearization/persistence work and any external resource controller whose state is claimed to be released; a SQLite-only transaction cannot stand in for a non-atomic external effect.

`outputs/rdinp-v05-lease-expiry-scheduler-candidate-v1.py` implements only these safe-integer arithmetic checks. Its `leaseAnchorMs` mirrors the resource-ledger candidate's conservative pre-persistence sample; it is not asserted to be the exact external-resource linearization instant. `outputs/rdinp-v05-lease-expiry-scheduler-candidate-v1.js` independently recomputes the same bound using `BigInt` intermediates; the Python test compares full JSON result objects on the exact boundary, positive margin, over-budget delay, and absolute-time overflow vectors. Inputs are explicitly unverified declarations; the result always retains `resourceLeaseProofStatus=OPEN`, `schedulerBoundEvidenceStatus=UNVERIFIED_INPUT`, `qualificationStatus=SYNTHETIC_ONLY`, and `fullProtocolQualified=false`. Tests also cover mismatched plan deadline, boolean-as-integer rejection, noncanonical decimal text and unsafe integer arguments.

Run the local synthetic tests from the workspace root:

```powershell
python -m unittest -v outputs.test_rdinp_v05_lease_expiry_scheduler_candidate_v1
```

The check does not schedule a worker, inspect a real timer, exercise a resource controller, validate a hard bound's evidence, change the accepted V0.5 plan, or close any research-owner decision. It only makes the already-open release-budget obligation executable and explicit.
