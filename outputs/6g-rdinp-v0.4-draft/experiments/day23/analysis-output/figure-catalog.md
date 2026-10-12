# Day 23 figure catalog

## figure-01-theory-vs-enumerated-maximum.svg

- **Purpose:** check whether the calculated bound agrees with the largest enumerated in-bound completion time.
- **Data:** `../../data/profile-summary.csv`; n=324 Profiles; color encodes B.
- **Observation:** every point lies on `y=x`.
- **Interpretation:** the finite enumeration reaches the analytical worst case and finds neither under-bound nor unexplained slack.
- **Implication:** equality must be accepted by the protocol guard.

## figure-02-boundary-verdicts.svg

- **Purpose:** show coverage of the six declared edge and assumption-violation classes.
- **Data:** `../../data/case-class-summary.csv`; n=324 per boundary class.
- **Observation:** all classes pass for all Profiles; failures are zero.
- **Interpretation:** short budgets reject early, while exceeded assumptions fail closed at the guard.
- **Implication:** add these six classes to conformance regression.

## figure-03-B-R-sensitivity.svg

- **Purpose:** expose the `B×R` interaction in the bound while holding `D=25, P=10, ε=1`.
- **Data:** analytical values from the declared grid.
- **Observation:** increasing B has no retransmission cost at B=0 and increases H linearly with slope R thereafter.
- **Interpretation:** loss tolerance and retry interval cannot be calibrated independently.
- **Implication:** Profile admission should reject large B/R combinations when the remaining deadline cannot cover their product.
