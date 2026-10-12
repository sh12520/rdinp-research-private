# Day58 v2 figure catalog

## Figure 1 — validity matrix after parser correction

- files: `figures/figure-01-validity-matrix.pdf`, `figures/figure-01-validity-matrix.svg`;
- purpose: localize incomplete cells in the fixed 3×2×2 matrix;
- data source: offline-corrected `matrix-validation-corrected.json`;
- plotted value: fully valid deterministic replicates out of three;
- caption requirement: state that only tcpdump singular/plural grammar was corrected and that no inferential error bars apply;
- observation: exactly two cells are 0/3—REQUEST/IN_BOUND at `B=1` and `B=2`; all other cells are 3/3;
- interpretation: failures are structured by the request-direction injector, not scattered across protocol conditions;
- implication: block the aggregate 36/36 claim and calibrate the injector before a new protocol matrix;
- caveat: a 3/3 cell is evidence for repeatability on this host, not a population success probability.

## Figure 2 — observed minus preregistered DROP count

- files: `figures/figure-02-drop-excess.pdf`, `figures/figure-02-drop-excess.svg`;
- purpose: test whether the validity pattern is explained by fault-activation error;
- data source: per-trial iptables counters and preregistered DROP counts;
- plotted value: mean `observed DROP − expected DROP` over three deterministic replicates;
- caption requirement: identify orange cells as exactly one excess request drop and note `n=3` per cell;
- observation: the same two cells have `+1`; all remaining cells have exact zero error;
- interpretation: the semantic failures coincide exactly with over-injection of request loss;
- implication: classify the six trials as invalid mechanism executions rather than protocol failures;
- caveat: the figure identifies the mechanism boundary but does not prove the specific netfilter internal stage.

## Figure 3 — local dispatch jitter

- files: `figures/figure-03-jitter.pdf`, `figures/figure-03-jitter.svg`;
- purpose: determine whether local dispatch timing could explain terminal errors;
- data source: client terminal records for all 36 trials;
- plotted variables: maximum send jitter for every trial and guard jitter for the 24 negative terminals, in milliseconds on a log scale;
- caption requirement: state the 20 ms candidate bound, fixed trial order, and that guard markers exist only for negative terminals;
- observation: every value lies between 0.043506 and 0.170066 ms, far below 20 ms;
- interpretation: no recorded local timing overrun explains the six semantic mismatches;
- implication: prioritize injector replacement, not enlargement of local timing budgets;
- caveat: these measurements do not establish WCET under system load or physical-radio operation.
