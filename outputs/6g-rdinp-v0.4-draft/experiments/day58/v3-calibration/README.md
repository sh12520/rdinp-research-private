# Day58 v3 injector calibration

This is calibration package v2. Package v1 stopped before N=2 evidence collection because this host rejected `1/day` with burst 2. V2 uses a distinct project, namespace, address, port and trial-ID space and calibrates one replacement fault injector before any v3 protocol matrix is authorized. It does not test the RDINP negotiation oracle.

The candidate is a fresh per-trial iptables `limit` match:

```text
--limit 1/hour --limit-burst N -j DROP
```

Because each calibration trial lasts less than one second and the rule is recreated for every trial, a one-token-per-hour refill cannot restore a token during a trial. Before any evidence is created, setup independently asks the kernel to accept burst values 1, 2 and 3; any rejection stops the run.

Fixed calibration matrix:

```text
N         = {0,1,2,3}
direction = {REQUEST,RESPONSE}
replicate = {1,2,3}
total     = 24 trials
```

Each trial transmits attempts 1–4. Request loss must yield server/client sequences `N+1..4`. Response loss must yield server sequence `1..4` and client sequence `N+1..4`. The iptables DROP counter must equal `N` exactly.

Passing 24/24 permits design of a separate v3 protocol experiment. It does not retroactively repair Day58 v2 and does not by itself support a protocol claim.
