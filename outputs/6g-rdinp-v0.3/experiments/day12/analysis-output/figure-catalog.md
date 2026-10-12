# Figure catalog

## figure-01-model-misspecification.svg

- **Purpose:** compare IID-max and burst-aware GE-max calibration at matched marginal loss rates.
- **Data:** `data/calibration-summary.csv`; n=200 calibration seeds per point.
- **Caption:** lines show mean held-out profile-bound violation rate; bars are bootstrap 95% CIs.
- **Notice:** IID calibration degrades as burst severity rises even though its marginal loss input is matched.
- **Decision:** average packet loss is insufficient calibration evidence for deterministic admission.
- **Caveat:** regimes are synthetic, not fitted field traces.

## figure-02-calibration-strategies.svg

- **Purpose:** compare the four estimators in the moderate burst regime.
- **Data:** `data/calibration-summary.csv`; n=200 calibration seeds per point.
- **Caption:** error bars are bootstrap 95% CIs over seeds; lower is better.
- **Notice:** more conservative burst estimators reduce violation rate.
- **Decision:** expose estimator and guard margin as auditable Profile metadata.
- **Caveat:** lower violations require larger message and timing budgets.

## figure-03-coverage-overhead.svg

- **Purpose:** expose the coverage-overhead trade-off instead of reporting coverage alone.
- **Data:** all 12 regime-strategy summary points.
- **Caption:** x is mean declared physical-transmission budget; y is held-out confirmation probability; point labels encode regime and strategy.
- **Notice:** guard margins move points toward higher coverage and higher declared budget.
- **Decision:** protocol policy needs both a target risk and a maximum acceptable budget.
- **Caveat:** intervals are omitted in this compact Pareto view and are available in Figures 1–2 and the statistical appendix.
