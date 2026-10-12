# Day60 B2 full-evidence figure catalog

## Figure 3 — `figures/figure-03-deadline-slack.svg`

- Purpose: verify the closed-deadline property for every trial rather than only an aggregate maximum.
- Data: 72 validation records; y-axis is `deadlineMs - clientElapsedMs`, grouped by B and colored by terminal state.
- Caption: state that each point is a trial, n=72, all values are positive, and colors encode exact terminal classes.
- Observation: the minimum slack is 223.259438 ms; no point approaches zero.
- Interpretation: the candidate contract is feasible on this host for the full diagnostic matrix.
- Decision impact: permit kernel-package implementation while retaining the same deadline values.
- Caveat: loopback relay timing is not namespace/kernel timing.

## Figure 4 — `figures/figure-04-send-jitter.svg`

- Purpose: test local initial-send dispatch against the frozen 20 ms bound.
- Data: all 72 per-trial `maxSendJitterMs` observations; dashed line is the declared 20 ms bound.
- Caption: state n=72, each point is one trial, and there are no inferred error bars.
- Observation: maximum jitter is 0.184702 ms, far below the bound.
- Interpretation: local dispatch did not consume meaningful timing budget in the server diagnostic.
- Decision impact: retain the existing 20 ms send-jitter bound for the kernel study.
- Caveat: the figure covers initial retry scheduling; it does not separately measure every post-intent exchange dispatch.

