# V3-A2 threat and scope model

Assumed during each bounded trial:

- endpoints are crash-free and non-Byzantine;
- the client local monotonic clock does not go backward;
- application code can schedule each attempt before its local deadline;
- fault injection follows the frozen plan;
- control start/finish messages are orchestration traffic and are not included
  in the probe loss schedule.

Covered faults:

- deterministic request suppression;
- deterministic response suppression;
- the legal `B=2` composed trace that requires attempt 9;
- complete request or response suppression causing bounded failure.

Detected but excluded from confirmatory eligibility:

- an uncontrolled gap between client `sendto()` completion and relay
  application ingress;
- a relay/server forwarding gap, response egress gap, duplicate identity or
  adjacent-layer payload-hash mismatch;
- any observed trajectory that differs from the frozen injection trajectory.

These conditions trigger fail-closed diagnostics and explicit matrix abort.
They do not become planned loss after the fact.

Not covered:

- attribution of a detected ingress gap to a specific kernel, NIC, queue,
  socket buffer or physical network segment without packet capture;
- safety under arbitrary packet corruption, reordering or duplication;
- process crash, Byzantine behavior or compromised evidence;
- kernel queueing/netem fidelity;
- clock-offset correctness, frequency stability or wall-clock steps;
- cryptographic authentication and replay protection.

The gateway is an application-layer experimental instrument. A successful run
supports the retry state machine and cross-layer evidence claim, not a claim
that the physical path itself exhibited the injected loss. Exact multiset and
payload continuity gates prevent duplicates or substitutions from being hidden
by set projection.
