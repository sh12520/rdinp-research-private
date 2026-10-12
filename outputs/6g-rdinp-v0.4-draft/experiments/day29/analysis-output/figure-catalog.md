# Day29 figure catalog

## figure-01-decision-source-by-fault.svg

- Purpose: distinguish when recovery may choose a new value from when it must preserve an accepted value.
- Data: 8 exact scenarios per fault point; no error bars.
- Observation: only failure after promises and before ACCEPT selects the recovery-request value; all later points preserve the initial value.
- Implication: the highest accepted value returned by the promise quorum is a mandatory recovery input.

## figure-02-quorum-gate.svg

- Purpose: test progress with one failed replica and fail-closed behavior with two failed replicas.
- Data: 40 quorum-eligible and 3 no-quorum scenarios; exact counts.
- Observation: every eligible case safely completes and repairs; every no-quorum case refuses a decision.
- Implication: deterministic admission must depend on majority availability rather than replica count alone.
