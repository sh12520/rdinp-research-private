# Day 22 figure catalog

## figure-01-preservation-comparison.svg

- **Purpose:** compare valid-race protection across adaptive and fixed policies.
- **Data:** `../../data/condition-summary.csv`; 1000 seeds per policy/profile; denominator is `validRaceN`.
- **Caption:** bars are point preservation rates; error bars are 95% Wilson intervals.
- **Observation:** adaptive equals the Day-20 calibrated fixed choice in every profile.
- **Implication:** no coverage evidence supports retaining adaptive complexity.
- **Caveat:** equality on finite synthetic seeds is not equivalence proof.

## figure-02-pending-cost-comparison.svg

- **Purpose:** test whether adaptive decisions reduce the resource cost of safety.
- **Data:** `../../data/condition-summary.csv`; means over all 1000 paired trials; error bars are normal-approximation 95% CIs for the mean, with bootstrap paired effects reported separately.
- **Observation:** adaptive saves against universal 65 ms in mild/moderate profiles, but does not beat the per-Profile fixed choice.
- **Implication:** retain calibrated Profile policy rather than online posterior logic.
- **Caveat:** the occupancy distribution is zero-inflated; inference uses the paired non-parametric analysis, not visual CI overlap.

## figure-03-adaptive-selection.svg

- **Purpose:** show what the posterior policy actually selects.
- **Data:** adaptive rows in `../../data/seed-level-results.csv`; stacked fractions sum to 100% within profile.
- **Observation:** mild collapses to 30 ms, severe to 65 ms, and only moderate mixes 50/65 ms.
- **Implication:** the estimator mostly recovers static Profile severity rather than useful within-Profile variation.
- **Caveat:** thresholds are deliberately not tuned on these evaluation seeds.
