# Day 23 strict analysis report

## Locked questions

1. Does `H_X=B_X×R_X+D_X+P_X+2ε` upper-bound every enumerated path that satisfies the declared assumptions?
2. Is equality inclusive, and is a guard shorter by exactly 1 ms rejected before transmission?
3. When one assumption is exceeded by its smallest grid step, does the protocol terminate at the guard without claiming success or violating the deadline?

## Evidence inventory

- 324 Profiles from the full Cartesian product `4×3×3×3×3`.
- 15,174 executable cases: in-bound component combinations plus 1,944 declared boundary cases.
- Unit of analysis: one deterministic Profile-case combination. There is no random sampling or seed selection.
- Bound range: 5–300 ms; mean 101.500 ms, sample SD 63.233 ms, median 95.000 ms.

## Exact verification table

| Case class | n | Passed | Failed | Success claims | Deadline violations |
|---|---:|---:|---:|---:|---:|
| in-bound-grid | 13230 | 13230 | 0 | 13230 | 0 |
| exact-bound | 324 | 324 | 0 | 324 | 0 |
| short-by-1ms | 324 | 324 | 0 | 0 | 0 |
| loss-B-plus-1 | 324 | 324 | 0 | 0 | 0 |
| delay-D-plus-1ms | 324 | 324 | 0 | 0 | 0 |
| processing-P-plus-1ms | 324 | 324 | 0 | 0 | 0 |
| clock-2E-plus-1ms | 324 | 324 | 0 | 0 | 0 |

## Findings

Every in-bound case completed no later than `H_X`. For every Profile, the enumerated maximum completion time equals the calculated bound exactly, so `boundMinusObservedMaxMs=0` for all 324 Profiles. Equality must therefore be accepted, not treated as expiration.

A guard of `H_X−1 ms` was rejected before transmission in all 324 Profiles. Each smallest assumption violation (`B+1` losses, `D+1 ms`, `P+1 ms` or `2ε+1 ms`) terminated at the admitted guard, produced no success claim and caused no deadline violation.

The implementation deliberately reports the observable error `ASSUMPTION_BOUND_EXCEEDED`. The injected cause is retained only as experiment ground truth because silence at the guard does not reveal whether loss, delay, processing or clock skew was responsible.

## Decision

The finite grid supports promoting the four timing guards into the V0.4 conformance suite. The result is bounded verification, not a proof over all integers and not evidence that a real radio link satisfies the Profile assumptions.

## Limitations

- Component points are `{0, midpoint, maximum}`, not every integer within each range.
- The path model is additive and does not model queue coupling, scheduler jitter or correlated processing delay.
- Assumption violations demonstrate safe termination, not successful delivery.
- No inferential test or confidence interval is reported because the grid is exhaustively enumerated rather than randomly sampled.
