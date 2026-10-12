# Day 24 figure catalog

## figure-01-capacity-violation-vs-concurrency.svg

- **Purpose:** identify which mechanisms remain safe as concurrent negotiations increase.
- **Data:** `../../data/condition-summary.csv`; γ=0.5, loss=0.15; n=300 paired seeds per point; Wilson intervals.
- **Observation:** both RDINP variants remain at zero while constructed non-reservation baselines rise.
- **Implication:** atomic lower-bound reservation is necessary for no-oversell in this model.

## figure-02-safe-utilization-vs-concurrency.svg

- **Purpose:** compare useful utilization without rewarding unsafe overcommit.
- **Data:** same focal slice; means and 95% mean CIs.
- **Observation:** unsafe scenarios collapse to zero in the baselines; RDINP retains bounded utilization.
- **Implication:** report utilization jointly with safety, never alone.

## figure-03-inflight-preservation-vs-change.svg

- **Purpose:** isolate `REVOKE_PENDING` from the shared RDINP reservation core.
- **Data:** N=8, loss=0.15; race-level rates with Wilson intervals.
- **Observation:** full RDINP preserves eligible races; immediate-release ablation rejects them.
- **Implication:** keep pending protection independently of the no-oversell mechanism.

## figure-04-pending-cost-vs-change.svg

- **Purpose:** quantify the explicit resource-time price of pending protection.
- **Data:** N=8, loss=0.15; mean pending-only occupancy and 95% mean CIs.
- **Observation:** only full RDINP pays pending-state cost, increasing with change probability.
- **Implication:** use the minimum proven receive window and avoid holding until the global deadline.
