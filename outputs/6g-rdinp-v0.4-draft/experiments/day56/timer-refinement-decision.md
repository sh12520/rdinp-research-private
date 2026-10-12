# Timer refinement decision

## Refined bounds

Let:

- `B` be the maximum consecutive lost attempts;
- `R` be the absolute retry release interval;
- `S` be the successful request/response exchange bound measured from actual send until the response is available to the local socket;
- `J_send` be the timer release-to-send dispatch bound;
- `J_recv` be the socket availability-to-valid-response dispatch bound;
- `J_guard` be the final-guard release-to-terminal dispatch bound.

Then:

```text
responseGuard = t0 + B·R + J_send + S + J_recv
terminalDeadline = responseGuard + J_guard
admit iff availableDeadline >= B·R + J_send + S + J_recv + J_guard
```

The response interval is closed. A matching valid response whose dispatch is due at `responseGuard` precedes the guard. The guard callback may execute no later than `J_guard` after that point. A retry callback observed after the certified response guard must not send.

## Why the three J terms remain separate

`J_send`, `J_recv`, and `J_guard` have different enforcement points and failure evidence. Collapsing them into one number is algebraically possible but prevents an implementation from identifying which local contract failed. The production interface may later provide a derived total in addition to the three signed components.

## Compatibility decision

V0.4 contains none of these fields and does not bind a certified execution environment. Treating them as implicit zero is falsified by Day55. Therefore adding them as required deterministic-admission inputs is a breaking change, not a silent V0.4 clarification.

The current preference is a separately signed `TIMER_EXECUTION_CONTRACT`, referenced by identifier and digest from the timing Profile. This allows multiple certified execution environments without repeating WCET values in every negotiation, while binding values, validity interval, evidence reference and signature scope. The research Schema uses `0.5-research`; it is not registered or exposed through production OpenAPI.

## Gate

The formula and finite model may advance to a V0.5 interface proposal because four positive configurations pass and three faulty refinements produce the intended counterexamples. It may not be called an operational hard-real-time guarantee until a platform supplies valid WCET/certificate evidence and Day57–59 network-layer evidence exists.
