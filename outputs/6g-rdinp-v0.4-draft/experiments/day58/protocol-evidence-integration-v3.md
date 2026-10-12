# Day58 v3 evidence-to-protocol integration

Status: evidence-backed design input for the next RDINP protocol revision. This note separates what the kernel experiment establishes from what remains to be demonstrated.

## Evidence identity

- result archive: `rdinp-day58-v3-protocol-result.tar.gz`
- archive bytes: 27,235
- archive SHA-256: `22f930e985021d05e07586d889a39b96ce6bbf4d13cd24e74c305efea5f96eac`
- validation JSON SHA-256: `481c144c2a772ba3ff0f4c47546cfc80b0f0285f6f76b841f68097835873ccb2`
- decision: `FORMAL_V3_MATRIX_PASS`

## Normative transport requirements supported by the experiment

For a negotiated consecutive-loss bound `B`, an implementation using this transport profile SHALL:

1. set `maxAttempts = B + 1`;
2. dispatch retries on an absolute schedule with retry interval `R`, rather than recursively sleeping after completion;
3. evaluate `responseGuard = B*R + JSend + S + JRecv`;
4. evaluate `terminalDeadline = responseGuard + JGuard`;
5. emit exactly one terminal outcome;
6. produce `RESPONSE_ACCEPTED` only when a valid, identity-matched response arrives within the guard;
7. produce `ASSUMPTION_BOUND_EXCEEDED` by the terminal deadline when all `B+1` attempts are consumed without an acceptable response;
8. classify a local dispatch-bound violation separately as `LOCAL_SCHEDULER_OVERRUN`;
9. bind trial/negotiation identity and attempt number across application logs and wire evidence;
10. retain counters sufficient to show that the configured fault condition actually occurred.

These requirements are supported for the frozen profile `R=50 ms`, `S=30 ms`, `JSend=20 ms`, `JRecv=20 ms`, `JGuard=20 ms`, `B={0,1,2}`, on the tested Ubuntu 18.04 / Linux 5.4 host and namespace topology.

## Supported safety and termination statement

Within the tested domain, the mechanism distinguished the assumption boundary without overlap:

- bounded cases: 18/18 `RESPONSE_ACCEPTED`;
- B+1 cases: 18/18 `ASSUMPTION_BOUND_EXCEEDED`;
- false acceptance beyond the bound: 0/18;
- false bound-exceeded result within the bound: 0/18.

This supports a deterministic *conditional* guarantee: if the declared timing and consecutive-loss assumptions hold, the protocol reaches the required successful outcome; if the injected loss exceeds the declared bound by one, it reaches a non-success terminal outcome by the deadline. It does not establish a probabilistic radio reliability rate or a population-wide latency distribution.

## Timing observations and parameter status

- maximum send-dispatch jitter: 0.358781 ms, 1.794% of `JSend`;
- maximum guard-dispatch jitter: 0.338142 ms, 1.691% of `JGuard`;
- maximum accepted-response latency: 20.761840 ms, leaving 9.238160 ms below `S`;
- minimum negative-terminal deadline slack: 19.661858 ms;
- kernel capture drops: zero.

The first trial had the largest response latency; packet timing is consistent with a cold-start or neighbor-resolution effect, but the UDP-only capture cannot prove that cause. Therefore `S=30 ms` remains a candidate bound for this host profile and SHALL NOT yet be generalized to other machines or wireless paths.

## Required resource-aware extension

The next experiment must keep this validated transport mechanism fixed and add one independent variable: time-varying resource feasibility. Each intent negotiation must carry a signed or hash-bound resource snapshot containing at least:

- `resourceEpoch` and `snapshotTime`;
- requested resource vector and units;
- available/capacity vector;
- reservation expiry and decision deadline;
- `profileId`, `profileVersion`, `B`, `R`, `S`, `JSend`, `JRecv`, `JGuard`;
- deterministic feasibility rule and terminal reason code.

The next state-machine oracle should require:

| condition | required terminal result |
|---|---|
| response within transport bound and resource vector feasible at the bound epoch | `RESOURCE_COMMITTED` |
| response within transport bound but resource vector infeasible | `RESOURCE_REJECTED` |
| resource epoch changes before commit and the new snapshot is feasible | deterministic re-evaluation under a bounded revision rule |
| resource epoch changes and feasibility cannot be certified before deadline | `RESOURCE_STATE_UNCERTAIN` or deterministic reject |
| loss exceeds `B` | `ASSUMPTION_BOUND_EXCEEDED` |
| local scheduler exceeds its bound | `LOCAL_SCHEDULER_OVERRUN` |

The principal scientific test is no longer whether UDP retries work. It is whether every participant reaches the same resource-feasible terminal result before the deadline when resource state changes during negotiation, and whether the protocol fails closed when that result cannot be certified.

## Claim boundary

Do not claim that Day58 validates resource awareness, multi-agent agreement, cryptographic integrity or 6G mobility. The defensible claim is narrower: a calibrated Linux-kernel experiment validated the selected bounded-loss transport and terminal semantics for 36 preregistered conditions on one host. That transport can now be treated as a fixed lower-layer mechanism while the resource-aware agreement layer is evaluated.
