# V3-B0 terminal-latch timing endpoint audit

Date: 2026-09-24  
Status: local consistency audit only; D11 remains OPEN; no protocol decision, host measurement, or qualification is made.

## Finding

The candidate A=9 arithmetic currently gives a **semantic-response** margin, not a demonstrated terminal-latch margin. The synthetic profile registers `responseAcceptanceRule = semanticDecisionMonoNs < ...` and `maxSuccessfulResponseLatencyNs = 70,000,000 ns`. Its dispatch bound is 100,000 ns, RTO is 80,000,000 ns, and A is 9, so:

```text
semantic-end margin = RTO - (8 × D + R_semantic)
                    = 80,000,000 - (8 × 100,000 + 70,000,000)
                    = 9,200,000 ns
```

The candidate D11 linearization recommendation is B+L2, where a response wins only when its atomic `terminalLatchMonoNs` is strictly before both the attempt cutoff and immutable operation deadline. The operation-timing contract separately defines `R_i` to end at `semanticDecisionMonoNs` and says the latch endpoint is still undecided. The profile has no registered semantic-to-latch bound `Q_latch` and no end-to-terminal-latch response bound.

Therefore the existing 9.2 ms margin is **unallocated**, not proven scheduler slack. If L2 is selected and semantic completion is the measured component, the deadline proof needs a registered, justified bound satisfying:

```text
RTO - (8 × D + R_semantic + Q_latch) > 0
```

Equivalently, if `Rmax` is instead defined end-to-end from the matched attempt's successful `sendto` return through the winning terminal latch, the proof is `8 × D + R_terminal-latch < RTO`. The exact endpoint must be the same in the timing profile, endpoint state machine, raw ledger, evaluator, and preregistration. Equality fails because the cutoff is strict.

## Existing boundary counterexample

The D11 finite race result already includes `semantic_decision_before_deadline_latch_at_deadline`: under policy B, semantic decision is accepted and its semantic timing claim passes, but the terminal-latch policy returns `NO_RESPONSE_ACCEPTED` because the latch is exactly at the strict RTO/deadline boundary. This is a synthetic trace, not a host observation; it demonstrates why the two endpoints cannot be silently conflated.

## Decision gate

Before any V3-B0 timing claim can be closed, the research owner must choose one of these consistent contracts:

1. **L1 / semantic endpoint:** protocol completion and timing claim both linearize at semantic decision; preserve an atomic exactly-once outcome rule and define concurrency ordering there.
2. **L2 / latch endpoint:** keep semantic decision as diagnostic, but bind A, RTO, D, `R_terminal-latch` (or `R_semantic + Q_latch`), and strict cutoffs to the latch event. Require a defensible bound for every component in the claimed runtime domain.
3. **Separate claims:** explicitly limit one claim to semantic-validation timing and another to terminal-latch completion. Do not infer the latter from the former without a bounded `Q_latch`.

No option is selected here. D11 remains open, the existing 80 ms / 100 μs / 70 ms profile remains `SYNTHETIC_ONLY`, and this audit does not alter snapshot v29 or any historical experiment evidence.

## Reproduction

Run `python -B outputs/test_rdinp_v3b0_terminal_latch_timing_endpoint.py` and then `python -B outputs/audit_rdinp_v3b0_terminal_latch_timing_endpoint.py`. The checker refuses to overwrite its result JSON and hash-binds the five source artifacts it read. Its output is `rdinp-v3b0-terminal-latch-timing-endpoint-audit-v1-20260924.json`.
