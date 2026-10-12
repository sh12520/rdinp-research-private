# V3-A threat and scope model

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

Not covered:

- packet corruption, reordering, duplication by the real network;
- process crash, Byzantine behavior or compromised evidence;
- kernel queueing/netem fidelity;
- clock-offset correctness, frequency stability or wall-clock steps;
- cryptographic authentication and replay protection.

The gateway is an application-layer experimental instrument. A successful run
supports the retry state machine and cross-layer evidence claim, not a claim
that the physical path itself exhibited the injected loss.

