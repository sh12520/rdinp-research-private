# Figure catalog

## figure-01-bound-validation.svg

- **Purpose:** test whether executable worst-case latency equals the analytical bound across 48 profiles.
- **Data:** `data/deterministic-boundary.csv`.
- **Caption requirements:** points are parameter configurations; dashed line is `observed = predicted`; no stochastic error bars apply because each point is an explicit worst-case enumeration.
- **Observation:** all points lie on the equality line and all directional budgets match.
- **Interpretation:** the implementation realizes the timing formula on the enumerated grid.
- **Caveat:** formula/implementation agreement does not validate the channel assumptions themselves.

## figure-02-deadline-safe-decision.svg

- **Purpose:** show how admission affects deterministic-decision probability around the 302 ms declared bound.
- **Data:** `data/network-summary.csv`, p(loss)=0.15, n=500 paired seeds per point.
- **Caption requirements:** error bars are 95% Wilson intervals; solid blue is RDINP; dashed orange is the constructed best-effort baseline.
- **Observation:** RDINP rejects deterministically at 250 ms; at admissible deadlines the two methods share channel-level success because retry resources are matched.
- **Interpretation:** the benefit is predictable admission/failure semantics, not physical-link improvement.
- **Caveat:** the figure does not display confirmation-rate sacrifice at 250 ms; caption must state RDINP confirmation is zero there.

## figure-03-contention-safety.svg

- **Purpose:** compare no-oversell probability as concurrent agent count rises.
- **Data:** `data/resource-summary.csv`, n=500 paired seeds per point.
- **Caption requirements:** capacity=100, per-agent demand is discrete uniform 10–30, error bars are 95% Wilson intervals.
- **Observation:** atomic tentative reservations keep RDINP at 100%; the stale-read baseline deteriorates with contention.
- **Interpretation:** resource-aware intent negotiation requires an isolation mechanism, not only resource fields in JSON.
- **Caveat:** the baseline deliberately omits distributed locking/reservation to isolate this mechanism.
