# Day59 statistical appendix

## Analysis unit and design

- unit: one complete protocol trial;
- n=12 total; n=3 per resource scenario;
- fixed host/topology and deterministic event-boundary interventions;
- no random sampling, no independent baseline mechanism, no inferential hypothesis test.

## Descriptive timing

| Scenario | Metric | n | Mean | SD | Median | Min | Max | Unit |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `STABLE_FEASIBLE` | `terminalLatencyMs` | 3 | 70.307 | 9.893 | 70.322 | 60.407 | 80.193 | ms |
| `STABLE_FEASIBLE` | `deadlineSlackMs` | 3 | 1929.693 | 9.893 | 1929.678 | 1919.807 | 1939.593 | ms |
| `STABLE_FEASIBLE` | `intentFirstRttMs` | 3 | 24.445 | 7.810 | 22.963 | 17.481 | 32.889 | ms |
| `STABLE_FEASIBLE` | `intentReplayRttMs` | 3 | 10.791 | 0.306 | 10.797 | 10.482 | 11.094 | ms |
| `STABLE_FEASIBLE` | `commitFirstRttMs` | 3 | 22.908 | 2.502 | 23.895 | 20.064 | 24.767 | ms |
| `STABLE_FEASIBLE` | `commitReplayRttMs` | 3 | 10.922 | 0.046 | 10.898 | 10.893 | 10.976 | ms |
| `STABLE_INFEASIBLE` | `terminalLatencyMs` | 3 | 36.539 | 3.927 | 34.885 | 33.709 | 41.022 | ms |
| `STABLE_INFEASIBLE` | `deadlineSlackMs` | 3 | 1963.461 | 3.927 | 1965.115 | 1958.978 | 1966.291 | ms |
| `STABLE_INFEASIBLE` | `intentFirstRttMs` | 3 | 25.182 | 3.769 | 23.625 | 22.441 | 29.480 | ms |
| `STABLE_INFEASIBLE` | `intentReplayRttMs` | 3 | 10.893 | 0.058 | 10.917 | 10.827 | 10.936 | ms |
| `EPOCH_BEFORE_RESERVE` | `terminalLatencyMs` | 3 | 37.656 | 0.262 | 37.580 | 37.440 | 37.948 | ms |
| `EPOCH_BEFORE_RESERVE` | `deadlineSlackMs` | 3 | 1962.344 | 0.262 | 1962.420 | 1962.052 | 1962.560 | ms |
| `EPOCH_BEFORE_RESERVE` | `intentFirstRttMs` | 3 | 26.481 | 0.170 | 26.438 | 26.336 | 26.669 | ms |
| `EPOCH_BEFORE_RESERVE` | `intentReplayRttMs` | 3 | 10.732 | 0.180 | 10.764 | 10.538 | 10.894 | ms |
| `EPOCH_AFTER_RESERVE` | `terminalLatencyMs` | 3 | 97.346 | 25.881 | 105.382 | 68.399 | 118.255 | ms |
| `EPOCH_AFTER_RESERVE` | `deadlineSlackMs` | 3 | 1902.654 | 25.881 | 1894.618 | 1881.745 | 1931.601 | ms |
| `EPOCH_AFTER_RESERVE` | `intentFirstRttMs` | 3 | 24.083 | 5.994 | 22.666 | 18.924 | 30.658 | ms |
| `EPOCH_AFTER_RESERVE` | `intentReplayRttMs` | 3 | 35.817 | 14.454 | 41.758 | 19.339 | 46.354 | ms |
| `EPOCH_AFTER_RESERVE` | `commitFirstRttMs` | 3 | 25.460 | 6.214 | 28.788 | 18.291 | 29.302 | ms |
| `EPOCH_AFTER_RESERVE` | `commitReplayRttMs` | 3 | 10.711 | 0.224 | 10.594 | 10.570 | 10.970 | ms |

## Exact categorical evidence

| Gate | Passed / expected |
|---|---:|
| `aggregatePcapRecords` | 1/1 |
| `capture` | 12/12 |
| `deadlineTermination` | 12/12 |
| `decisionDigestAgreement` | 12/12 |
| `exactEventSequence` | 12/12 |
| `idempotentSideEffects` | 12/12 |
| `noOrphanReservation` | 12/12 |
| `noOversell` | 12/12 |
| `preregisteredPlan` | 1/1 |
| `resourceEpochTransition` | 12/12 |
| `resourceFeasibility` | 12/12 |
| `semanticOracle` | 12/12 |
| `terminalAgreement` | 12/12 |
| `trialsValid` | 12/12 |

## Why no inferential test is reported

The three repetitions per scenario share one host, topology and deterministic schedule; treating them as independent population samples would be pseudoreplication. The outcome contrasts are also specified by different semantic scenarios rather than competing methods. Exact pass counts and descriptive timing are therefore the appropriate analysis. No multiple-comparison correction or effect size is applicable to the frozen semantic oracle.

## Integrity identifiers

- archive SHA-256: `ed274d391d26950e17f8ce44c619dc2c77eb9e2525010230f469ca8267710b4f`
- validation SHA-256: `0758c71d53f96a580778588362508930203160cb17175712b4f60c74468a068e`
- stable evidence-tree SHA-256: `b29f6f1b10f7c8234d64ef0dadf2c9fac2072285f479c5bf59f1ca8ba8c8b482`
