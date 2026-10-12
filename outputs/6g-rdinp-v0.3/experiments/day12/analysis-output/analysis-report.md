# Day 12 strict analysis report

## Locked questions

1. Does IID loss-model calibration underestimate profile-bound violations when the actual channel has Gilbert–Elliott burst correlation?
2. How do P95, observed maximum and maximum-plus-2 estimators trade declared overhead for empirical coverage?
3. Can an empirically calibrated loss bound be called deterministic without a lower-layer contract?

## Evidence inventory

- Three predeclared Gilbert–Elliott regimes: mild, moderate and severe.
- 200 independent calibration seeds per regime.
- Each seed uses independent 4000-packet training traces per direction and 250 test negotiations.
- Four strategies are evaluated on the same held-out test bursts, yielding 2400 seed-level rows and 600000 negotiation evaluations.
- Censored 64-packet start bursts: 0.

## Key findings

In the moderate regime, IID-max calibration produced a mean profile violation rate of 0.077, while GE-train-max produced 0.002. The matched marginal packet-loss rate is the same; the difference comes from burst correlation and model specification.

Adding a two-loss guard margin reduced violations further, but increased both declared transmission budget and worst-case deadline. The correct operating point therefore depends on an explicit acceptable violation probability and resource budget; it cannot be chosen from packet-loss average alone.

Most importantly, all four estimators remain `EMPIRICAL_PROBABILISTIC`. A finite historical maximum does not prove a future absolute maximum. RDINP may use such a profile for risk-aware service, but `eligibleForDeterministicAdmission` must remain false unless a lower layer supplies an enforceable bound or a formally justified envelope.

## Decision

- Add calibration provenance, validity window, assurance class and telemetry digest to the future V0.4 profile extension.
- Separate `DETERMINISTIC_BOUNDED` from `EMPIRICAL_PROBABILISTIC` service classes.
- Never infer a deterministic contract solely from a measured maximum burst.
- Next external-validity step: accept ns-3 or real packet traces through the same calibration interface.
