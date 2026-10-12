# Day 19 figure catalog

## figure-01-four-method-main-comparison.svg

- **Purpose:** compare the four mechanisms on the focal safety/deadline outcomes.
- **Data:** `../../data/condition-summary.csv`; loss=0.15, revoke=0.5, deadline=265 ms; n=400 paired seeds per bar.
- **Caption requirements:** bars are rates; error bars are 95% Wilson intervals; state that A2A-style methods are constructed baselines.
- **Observation:** inspect safe termination jointly with deadline success, consistency and no-oversell; no single bar is a sufficient performance claim.
- **Interpretation:** the full mechanism's value is the conjunction of deadline semantics and resource safety.
- **Caveat:** the short-deadline pre-admission trade-off appears in the CSV, not this focal panel.

## figure-02-revocation-robustness.svg

- **Purpose:** test whether successful safe completion degrades as destructive-revoke probability rises.
- **Data:** `../../data/condition-summary.csv`; loss=0.15, deadline=265 ms; n=400 per point.
- **Caption requirements:** y is safe deadline-success rate; intervals are 95% Wilson; colors and line patterns jointly identify methods.
- **Observation:** compare the slope of the full mechanism with the no-pending ablation.
- **Interpretation:** divergence under revoke, but not at revoke=0, attributes commit preservation to the pending rule rather than the shared RDINP core.
- **Caveat:** revoke timing is deliberately placed inside the COMMIT flight when the race is sampled.

## figure-03-pending-resource-cost.svg

- **Purpose:** quantify the temporary capacity cost paid for race safety.
- **Data:** `../../data/condition-summary.csv`; loss=0.15, deadline=265 ms; n=400 per point.
- **Caption requirements:** y is normalized by the displayed maximum resource-unit·ms; intervals are 95% CIs of the mean.
- **Observation:** only the full mechanism retains capacity after revoke; cost rises with race frequency.
- **Interpretation:** `reservationUntil` should be tuned as a minimum sufficient receive window, not made arbitrarily long.
- **Caveat:** resource-unit·ms is a simulator occupancy measure, not monetary or energy cost.
