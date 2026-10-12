# Day30 figure catalog

## figure-01-scenario-gates.svg

- Purpose: show whether every process-level fault class satisfies both expected outcome and single-decision safety.
- Data: 12 classes × 3 independent transaction IDs; exact pass counts, no error bars.
- Observation: all declared gates pass in every repetition.
- Implication: retain the RPC prototype for the next formal/timing stage; do not broaden beyond the tested faults.

## figure-02-diagnostic-wall-time.svg

- Purpose: reveal process-level timing variability before designing a proper recovery-bound experiment.
- Data: per-class median and min–max across three repeats.
- Observation: scenarios have structurally different work and visible scheduler/startup variation.
- Implication: Day32 must time named recovery components under controlled load; these totals are not WCET evidence.
