# Day55 scheduler evidence vs V3-B0 candidate freshness margin

## Analysis question

Does the saved Day55 local scheduler study justify treating V3-B0's candidate 80 ms lifecycle RTO and MID freshness calculation as deterministic runtime guarantees?

## Observation

The raw Day55 ledger contains 176 executions. Recalculation reproduces its saved summaries: 168/176 exact expected outcomes; 176/176 safety invariants; zero late sends; maximum per-execution send-callback jitter 46.515 ms; and 76 final-guard callbacks, of which 71 were within the study's 20 ms diagnostic threshold. Maximum final-guard dispatch jitter was 76.850 ms. Five outcomes were explicitly classified `LOCAL_SCHEDULER_OVERRUN`; the study's deterministic timing gate remained `BLOCKED_LOCAL_SCHEDULER_BOUND`.

The current V3-B0 candidate MID calculation is 8,054.8255 ms remaining after the 200 ms guard, only 54.8255 ms above the 8,000 ms admission threshold. Under the same integer drift-pad formula, the maximum one-time additional age reserve that still passes is 54.820017 ms; one more nanosecond fails. Applying the two Day55 observed maxima separately as hypothetical single reserves leaves +8.305848 ms (send callback) and −22.032185 ms (final guard), respectively.

## Support and interpretation

The source manifest verified all 22 listed Day55 artifacts. An independent parser recalculated the row-level jitter and outcome metrics from the 176-line JSONL, checked both saved summaries, and recomputed the V3-B0 MID inequality. All five machine checks passed. The reconciliation snapshot is [rdinp-day55-v3b0-scheduler-freshness-reconciliation-20260923.json](../rdinp-day55-v3b0-scheduler-freshness-reconciliation-20260923.json); the raw-data checker is [reconcile_rdinp_day55_scheduler_with_v3b0_freshness.py](../reconcile_rdinp_day55_scheduler_with_v3b0_freshness.py).

The empirical jitter tails are shown in [figure 1](figures/figure-01-day55-jitter-ecdf.svg); the candidate arithmetic sensitivity and separate hypothetical markers are shown in [figure 2](figures/figure-02-v3b0-mid-freshness-reserve.svg). Figure 1 has no confidence bands because this is a descriptive, designed execution set. Figure 2 has no uncertainty bars because it plots an integer formula, not a stochastic estimate. Caption and interpretation requirements are in [figure-catalog.md](figure-catalog.md).

This supports a design warning, not a cross-study performance estimate: a candidate RTO and a loss-word proof do not themselves bound local timer dispatch or process scheduling. Day55's two jitter measures are different quantities from V3-B0's operation-start window, were collected in another runtime and topology, and are finite-sample observations—not certified execution bounds. They are shown separately and never summed or transferred into the V3-B0 model as facts.

## Constraint and decision

No inferential test, confidence interval, or effect size is reported: there is no valid treatment/baseline contrast, and these deterministic stress runs do not constitute a random sample of target wireless-host timing. Descriptive distributions and exact arithmetic are the appropriate evidence here.

Keep `RTO=80 ms` candidate-only. Before making a deterministic timing claim, define a per-host execution reserve with provenance and a defensible validation method, include it in the frozen MID age inequality, and make local deadline/window overrun a qualification failure. If no defensible runtime bound can be established, narrow the claim to conditional conformance on the qualified host profile. Do not tune the 80 ms value or freshness threshold after observing a run.

No endpoint, schema, preregistration, original Day55 data, or remote evidence was modified. No experiment was run.
