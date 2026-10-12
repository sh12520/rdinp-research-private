# RDINP V3-B0 timed bounded-loss composition audit

Date: 2026-09-23  
Status: local finite-model result; not runtime qualification, not a frozen profile, and not a remote experiment.

## Question

The earlier finite loss-word model showed that, under a burst bound of `B=2` in each direction, `A=9` attempts has no unfulfilled request/response loss-word pair, while `A=8` has one. That result alone did not prove completion before an immutable operation deadline when local retry dispatch is delayed.

This audit composes the finite loss matrix with two explicit upper bounds:

- `D`: maximum local monotonic interval from a prior attempt's RTO expiry to the next attempt's successful `sendto` return.
- `Rmax`: maximum local monotonic interval from an attempt's successful `sendto` return to full validation and acceptance of its matching ACK/RESULT.

For first accepted attempt `i`, the conservative send offset is `(i-1)×(RTO+D)`. The fixed operation deadline is `A×RTO` from operation start, and the ACK cutoff is strictly before `min(send_i+RTO, operationDeadline)`. The worst A=9 completion bound is therefore `8×(RTO+D)+Rmax`; strict success requires `8×D+Rmax<RTO`.

## Enumeration and results

The checker independently regenerated the saved `A=1..9` loss-word matrix and matched its request-word, pair, failure, and minimum-delivery counts exactly. For each request/response loss pair, it also enumerated every possible ACK identity set allowed by the prior model's arbitrary server request ordering and response-loss mapping.

| Synthetic profile | `D` | `Rmax` | A=9 loss pairs | A=9 ACK identity mappings | Strictly timely mappings | Worst deadline margin | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| Interior reserve example | 100,000 ns | 70,000,000 ns | 10,812 | 250,778 | 250,778 | 9,200,000 ns | All modeled A=9 mappings complete before both cutoffs |
| One ns inside integer edge | 124,999 ns | 79,000,000 ns | 10,812 | 250,778 | 250,778 | 8 ns | Strictly passes mathematically; 8 ns is not an operational reserve |
| Exact deadline equality | 125,000 ns | 79,000,000 ns | 10,812 | 250,778 | 250,698 | 0 ns | 80 mappings reach the deadline and are rejected |
| Eight ns beyond deadline | 125,001 ns | 79,000,000 ns | 10,812 | 250,778 | 250,698 | −8 ns | 80 mappings are late and rejected |
| `Rmax = RTO` | 0 ns | 80,000,000 ns | 10,812 | 250,778 | 0 | 0 ns | Every mapping reaches its per-attempt cutoff and is rejected |

The worst legal success example has request word `DDDLLDLLD`, delivered attempt IDs `[1,2,3,6,9]`, response-loss word `LLDLL`, and possible successful ACK identity set `[9]`. At the interior example profile, attempt 9 is dispatched by 640,800,000 ns and its accepted-response upper bound is 710,800,000 ns, 9,200,000 ns before the 720,000,000 ns deadline.

For the interior example across `A=1..9`, the saved loss matrix remains unchanged. The A=8 matrix has 3,930 pairs, including one no-ACK counterexample; all 57,795 possible ACK mappings in its other traces meet the timing cutoffs. A no-ACK case must reach the frozen local refusal/timeout path; it is not converted into success. At A=9, all 10,812 loss pairs have at least one ACK mapping, and all 250,778 mapping occurrences are strictly timely under the synthetic bounds.

The strict integer boundary for `RTO=80,000,000 ns`, `Rmax=79,000,000 ns`, `A=9` is `D≤124,999 ns`, because `8×D+Rmax<RTO`. The adjacent equality and late cases confirm that equality is rejected rather than rounded into success.

## Interpretation and limits

- The interior example is an arithmetic demonstration, not a measured `D` or `Rmax` for Windows, Linux, a server, a wireless link, or the relay.
- The 8 ns edge profile is only an integer-sensitivity check; it is far too small to be a defensible deployment reserve.
- The proof remains conditional on the registered `B=2` loss-word abstraction, one stop-and-wait logical operation, idempotent duplicate processing, arbitrary server request reordering as modeled, and every response timing bound being measured against the same endpoint's monotonic clock.
- No UTC comparison, cross-host monotonic subtraction, packet capture, actual UDP exchange, process-crash bound, or platform scheduling guarantee is established here.
- A finite run's maximum observed lag is not a universal upper bound. A formal profile needs a justified qualification envelope and must fail closed when evidence exceeds it.

## Artifacts and reproducibility

- Checker: `outputs/verify_rdinp_v3b0_retry_timing_composition.py`
- Result: `outputs/rdinp-v3b0-clock-qualification-v3-timed-loss-composition-v1-20260923.json`
- Checker SHA-256: `b2ca61bf8c2594ce90823fb83cf65f3280c658cea03a1207eeca2172473d5368`
- Result SHA-256: `8298a94973e116cc435644e5da08c6309b5ef4b5de114d1254ce5e6953bb3d26`
- Result status: `PASS_FINITE_TIMED_LOSS_COMPOSITION_NOT_RUNTIME_EVIDENCE`
- Assertions: 11/11 passed.

## Required work before any formal host run

1. Freeze the unresolved same-PROBE-attempt collision behavior and peer-visible terminal reason.
2. Choose a realistic reserve and register per-message-class `D`, `Rmax`, RTO, operation deadline, and phase deadline. The profile must be supported by a defensible platform qualification method, not merely a successful finite run.
3. Add the evidence fields, local-monotonic derivations, strict-cutoff semantics, bounds, and failure classifications to the schemas and semantic validator; negative-test malformed/missing/out-of-bound timing evidence.
4. Recompute freshness, TTL, transfer, trial, and matrix budgets with these bounds, then freeze package identity and plan hash.
5. Only after local gates pass, coordinate a single Windows/server run. This note does not authorize or start a remote run.
