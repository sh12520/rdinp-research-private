# Day 20 figure catalog

## figure-01-coverage-cost-pareto.svg

- **Purpose:** identify non-dominated slack choices on COMMIT preservation versus pending occupancy.
- **Data:** `../../data/pareto-frontier.csv`; n=1000 seeds per point.
- **Caption requirements:** x is mean occupancy over all trials; y is preservation among valid races; filled points are Pareto-efficient; labels are slack in ms.
- **Observation:** hold-to-deadline provides no coverage beyond the analytical guard but costs more.
- **Interpretation:** use the remaining transport bound, not the global deadline, to set reservation validity.
- **Caveat:** frontier positions depend on synthetic GE parameters.

## figure-02-preservation-vs-slack.svg

- **Purpose:** show how burst severity changes the slack needed for coverage.
- **Data:** `../../data/condition-summary.csv`; error bars are 95% Wilson intervals; race-subset n is recorded per point.
- **Observation:** coverage rises monotonically and reaches 100% at 65 ms for all profiles.
- **Interpretation:** shorter empirical slacks are assurance-class-specific; 65 ms is the configured analytical guard.
- **Caveat:** a successfully delivered COMMIT is required to enter the denominator.

## figure-03-blocking-vs-slack.svg

- **Purpose:** expose the utilization price of a longer safety window.
- **Data:** `../../data/condition-summary.csv`; y is blocking rate among revoked trials; error bars are 95% Wilson intervals.
- **Observation:** longer retention can block more replacement-profile competitors even after coverage has saturated.
- **Interpretation:** slack beyond the transport bound has no safety justification in this model.
- **Caveat:** blocked competitors do not retry in this mechanism-isolation experiment.
