# Figure catalog

## Figure 1 — `figures/figure-01-failure-layer-counts.svg`

- **Purpose:** Localize the missing identity across the six evidence layers for
  the rejected trial.
- **Data source:** Client, relay and server hash-chained ledgers.
- **Caption requirements:** Bars are exact unique identity counts, not estimates;
  expected counts come from the frozen plan.
- **Observation:** Client send has 26 identities; relay request and both server
  layers have 25. Client response has its planned 25.
- **Interpretation:** The missing datagram lies between client send and relay
  ingress, before the planned response-drop injection.
- **Decision implication:** Preserve the failed run and revise the cross-host
  oracle to separate uncontrolled ingress gaps from injected-loss fidelity.

## Figure 2 — `figures/figure-02-executed-trial-durations.svg`

- **Purpose:** Show the executed portion of the preregistered matrix and the
  fail-fast stopping point.
- **Data source:** Client trial hash ledger.
- **Caption requirements:** Values are local monotonic elapsed milliseconds;
  T1–T9 were accepted and T10 was rejected at finish.
- **Observation:** The rejected trial completed in about 498 ms, far below its
  5 s deadline; elapsed time did not cause the rejection.
- **Interpretation:** The failure is an identity/injection-fidelity mismatch,
  not a deadline overrun.
- **Decision implication:** Increasing the deadline would not repair this run.
