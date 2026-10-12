# Figure catalog

## Figure 1 — `figures/figure-01-terminal-coverage.svg`

- Purpose: verify that the complete 72-trial matrix reached the three frozen semantic outcome classes in their expected counts.
- Data source: user-reported server `summary.json`, `terminalDistribution` and `validTrials`.
- Caption requirement: state `n=72`, all rows valid, counts are exact matrix counts, and no error bars apply because these are not sampled estimates.
- Observation: 36 trials terminated at the assumption boundary, 18 committed, and 18 rejected; together they cover all 72 trials.
- Interpretation: application/resource semantics match the planned factorial distribution on the target host.
- Implication: semantic host qualification passes; kernel evidence is still required.
- Caveat: no per-trial artifacts were independently inspected locally.

## Figure 2 — `figures/figure-02-timing-contract.svg`

- Purpose: show why the old deadline is invalid and whether the candidate deadline has analytical and observed headroom.
- Data source: `oldTimingCounterexamples` and aggregate `maxClientElapsedMs` from the user-reported summary.
- Caption requirement: distinguish formula-derived bars from the dashed aggregate observed maximum; state that the maximum is not assigned to a specific `B`.
- Observation: the predicted final replay is 70 ms beyond every old deadline and 140 ms inside every candidate deadline. The global observed maximum is 170.142707 ms.
- Interpretation: the old formula omitted sequential exchanges. The candidate is feasible on this host for the executed diagnostic matrix.
- Implication: freeze the candidate timing before the kernel experiment.
- Caveat: the aggregate maximum cannot reveal within-cell variance or the trial that produced it.

