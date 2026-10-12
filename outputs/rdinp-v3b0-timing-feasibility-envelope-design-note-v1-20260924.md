# V3-B0 A=9 timing feasibility envelope

Date: 2026-09-24  
Status: exact conditional arithmetic and sensitivity analysis only; no host bound or D11 decision.

## Model

For B=2, A=9, an attempt-9 success has at most eight timeout-to-retry dispatch intervals. If `D` bounds each local expiry-to-next-successful-send return interval, and `C` bounds the matched successful attempt from `sendto` return through the selected protocol completion endpoint, then:

```text
worst completion = 8 × (RTO + D) + C
immutable deadline = 9 × RTO
strict margin = RTO - 8 × D - C
```

The integer-nanosecond gate is `strict margin > 0`. For fixed C, the largest integer D is `floor((RTO-C-1)/8)` when `RTO>C`; for fixed D, the largest integer C is `RTO-8D-1` when nonnegative. Equality is rejected.

## Candidate-class sensitivity

The model reads the 12-family registry and evaluates the ordinary 250 ms and freshness-critical 80 ms candidate RTO groups. It uses hypothetical D and C values only; each grid cell is not an observation or an assigned per-operation bound. The existing synthetic point `RTO=80 ms, D=100 μs, C=70 ms` leaves 9.2 ms arithmetic slack. Under the same synthetic C with ordinary RTO 250 ms, slack is 179.2 ms. If L2 is selected, all such slack must cover any semantic-to-latch interval not already included in C.

The exact freshness-class strict dispatch sensitivity for synthetic C=70 ms is `D<=1,249,999 ns`; at `1,250,000 ns`, margin is zero and fails. For ordinary RTO with the same C, the corresponding maximum integer D is `22,499,999 ns`. These edge values are mathematically exact but operationally poor targets (8 ns slack); they are included to test equality behavior, not to recommend deployment settings.

## Blocking interpretation

The registry has no assigned D, semantic response, or latch bound for any of the 12 families; D11 has not selected the protocol completion event. Consequently all per-family protocol gates remain blocked even where a hypothetical sensitivity point passes. Observed maxima must not be promoted to hard bounds; candidate RTOs remain unfrozen; separate host/network evidence is still required. No remote command or experiment is authorized by this analysis.

## Reproduction

Run `python -B outputs/test_rdinp_v3b0_timing_feasibility_envelope.py`, then `python -B outputs/analyze_rdinp_v3b0_timing_feasibility_envelope.py`. The calculator reads the endpoint-typed operation registry, refuses to overwrite its output, and preserves `D11`/host qualification as unresolved.
