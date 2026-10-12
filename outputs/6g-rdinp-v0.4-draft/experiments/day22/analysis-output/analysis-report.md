# Day 22 strict analysis report

## Locked questions

1. Can an observation-only GOOD/BAD posterior policy preserve as many valid revoke/COMMIT races as fixed 65 ms while reducing pending resource occupancy?
2. Does it outperform the simpler per-Profile fixed slack selected on Day 20?
3. Does the adaptive branch ever make an invalid deterministic-assurance claim?

## Evidence inventory

- Three Day-20 Gilbert–Elliott profiles and 1000 independent seeds per profile.
- Four paired policies per seed: fixed 30, 50, 65 ms and adaptive posterior; 12,000 policy-runs.
- Unit of analysis: one seed. All policies reuse the same random tape within profile and seed.
- The decision reads only observed PROPOSE attempts. COMMIT/ACK draws are future data and are not inputs.
- Thresholds 0.10 and 0.25 were declared before the full study run.

## Exact numeric summary

| Profile | Adaptive selection 30/50/65 (%) | Adaptive coverage | Day-20 fixed choice coverage | Adaptive mean cost | Fixed-choice mean cost | Adaptive−fixed choice | Saving vs fixed65 |
|---|---:|---:|---:|---:|---:|---:|---:|
| mild | 99.4/0.3/0.3 | 100.00% | 100.00% | 196.545 | 196.545 | +0.000 | +4.165 |
| moderate | 0.0/86.5/13.5 | 99.09% | 99.09% | 267.532 | 262.312 | +5.220 | +16.394 |
| severe | 0.0/0.0/100.0 | 100.00% | 100.00% | 305.563 | 305.563 | +0.000 | +0.000 |

## Findings

### Coverage

The adaptive policy matches the Day-20 per-Profile fixed choice on point coverage in all three profiles. It does not improve coverage. Mild almost always maps to 30 ms and severe maps entirely to 65 ms; the posterior therefore largely reconstructs the already-known Profile class.

### Resource cost

In the moderate profile, adaptive selection uses 65 ms for a subset of runs without preserving any additional valid race beyond fixed 50 ms. Its mean pending cost is therefore higher than the simpler calibrated fixed choice. Against a universal fixed 65 ms policy it can save cost in mild/moderate conditions, but the same or greater saving is already achieved by the Day-20 per-Profile choice.

### Assurance boundary

All 3,000 adaptive decisions are labelled `EMPIRICAL_PROBABILISTIC`; deterministic-eligibility claims are zero. Even when empirical coverage is 100% in these seeds, the policy does not establish a bounded-loss guarantee.

## Decision

Stop this adaptive branch after Day 22. For the current synthetic profiles, it adds estimator and threshold complexity without beating a static slack calibrated per Profile. Keep the code and negative result as an ablation. Revisit only if real radio traces show within-Profile non-stationarity that cannot be represented by signed Profile updates.

## Limitations

- Profiles and transitions are synthetic, not fitted to a physical 6G trace.
- The responder infers failed PROPOSE attempts from retry sequence/timing; an implementation must expose this observation explicitly.
- Profile parameters are treated as known; posterior parameter uncertainty is not modelled.
- Thresholds are predeclared heuristics and were not optimized. This avoids train/test leakage but does not prove no adaptive rule could help.
- Seeds are independent negotiations, not one continuously evolving deployed channel.
