# Descriptive statistics and arithmetic appendix

## Units and data

- **Day55 send jitter:** one maximum `jitterMs` per execution, computed as the maximum over that execution's recorded `SEND` events; 176 executions. Lower is less dispatch delay. It is a within-run maximum, not an individual-send population sample.
- **Day55 final-guard dispatch jitter:** `max(0, terminalAtMs - plannedGuardMs)` for the 76 rows whose outcome is `ASSUMPTION_BOUND_EXCEEDED` or `LOCAL_SCHEDULER_OVERRUN`; lower is less lateness. It is conditional on a guard terminal being observed.
- **V3-B0 arithmetic reserve:** deterministic integer-nanosecond sensitivity calculation, not a sampled measurement.

## Descriptive results

| Measure | n | Mean ± sample SD (ms) | Median (ms) | Q1–Q3 (ms) | P95 (ms) | Max (ms) | At/below 20 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| Per-execution maximum send jitter | 176 | 9.729 ± 7.025 | 9.992 | 4.468–13.983 | 18.472 | 46.515 | 170/176 |
| Final-guard dispatch jitter | 76 | 11.156 ± 11.246 | 9.716 | 5.747–13.872 | 21.619 | 76.850 | 71/76 |

Quantiles use linear interpolation at position `(n−1)p`. Standard deviations are sample SD (`ddof=1`). These are descriptive summaries of the recorded executions only. The empirical maxima are not WCET, scheduler, or future-run bounds.

## Outcome / design gate

- Exact expected outcomes: 168/176 (95.45%); eight cases remain failures in the source evidence.
- Safety invariants: 176/176; late sends: 0.
- `LOCAL_SCHEDULER_OVERRUN`: 5; final-guard callbacks: 76.
- Saved deterministic timing gate: `BLOCKED_LOCAL_SCHEDULER_BOUND`.

No confidence interval or significance test is appropriate for the question addressed here: Day55 and V3-B0 are not exchangeable groups, there is no randomized treatment comparison, and the Day55 designed traces do not sample a defined target-host timing population. No effect size is defined without a valid contrast. The 20 ms threshold is the Day55 diagnostic criterion; it is not a V3-B0 acceptance boundary.

## V3-B0 MID integer sensitivity

```text
target age                         1,000,000,000 ns
operation-start window reserve       25,000,000 ns
9 attempts × 80 ms                  720,000,000 ns
client completion age             1,745,000,000 ns
drift pad at 100,000 ppb                174,500 ns
freshness guard                    200,000,000 ns
remaining after guard             8,054,825,500 ns
minimum remaining                 8,000,000,000 ns
nominal margin                       54,825,500 ns
max one-time extra age reserve       54,820,017 ns
remaining at max reserve           8,000,000,000 ns
remaining with one more ns          7,999,999,999 ns
```

If each observed Day55 maximum is separately and hypothetically added once to the candidate age term, while all other assumptions remain fixed:

| Hypothetical single reserve | Remaining after guard | Margin vs 8 s | Arithmetic gate |
|---|---:|---:|---|
| 46,515,000 ns | 8,008,305,848 ns | +8,305,848 ns | pass |
| 76,850,000 ns | 7,977,967,815 ns | −22,032,185 ns | fail |

This is not a prediction of V3-B0 delay, nor evidence that either Day55 value is a valid reserve. The two measures are not combined.
