# V3-B0 timer-budget sensitivity audit using saved Day55 evidence

Date: 2026-09-23  
Status: local, read-only cross-study reconciliation; no V3 endpoint, remote host, or formal experiment was run. V3-B0 parameters remain candidates.

## Result in one sentence

The candidate V3-B0 MID calculation has only **54.8255 ms** of remaining-validity margin above the 8 s admission line; after accounting for drift rounding, the largest *single extra age reserve* that can be added while preserving the arithmetic gate is **54.820017 ms**. Day55 observed 46.515 ms maximum send-callback jitter and 76.850 ms maximum final-guard dispatch jitter. Those are not transferable or certified bounds, but they show why a nominal `RTO=80 ms` and an abstract loss-word proof alone cannot establish deterministic runtime behavior.

## Reproducible evidence

`outputs/reconcile_rdinp_day55_scheduler_with_v3b0_freshness.py` verifies all 22 entries in the Day55 `study-manifest.json`, recomputes the raw 176 JSONL executions, compares both saved summaries, and independently recomputes the V3-B0 MID freshness inequality. The immutable inputs and their digests are recorded in `outputs/rdinp-day55-v3b0-scheduler-freshness-reconciliation-20260923.json` (SHA-256 `5b0bff2279488ab3fa0d4465c2a085f0f366e460ce982d31a7414400ef6ca121`). All five reconciliation checks pass.

Day55 was a Windows-localhost Node.js UDP client with Python user-space proxy/gateway and HTTP/SQLite backend. Recomputed results:

| Measure | Result |
|---|---:|
| Executions | 176 |
| Expected exact outcomes | 168/176 |
| Safety invariants | 176/176 |
| Late sends | 0 |
| Max observed send-callback jitter | 46.515 ms |
| Final-guard callbacks / within 20 ms | 76 / 71 |
| Max observed final-guard dispatch jitter | 76.850 ms |
| Terminal `LOCAL_SCHEDULER_OVERRUN` | 5 |
| Deterministic timing gate | `BLOCKED_LOCAL_SCHEDULER_BOUND` |

The eight exact-outcome misses are retained as failures, not relabeled: the saved analysis reports five `LOCAL_SCHEDULER_OVERRUN` cases and three response/guard ordering races. This study is not cross-host, wireless, kernel-loss, or hard-real-time evidence.

## Arithmetic sensitivity, not a bound transfer

The candidate MID calculation is:

```text
age = target 1,000 ms + operation-start window 25 ms + 9 × 80 ms = 1,745 ms
remaining = 10,000 ms − age − ceil(age × 100,000 ppb) − 200 ms guard
          = 8,054.8255 ms
margin over the 8,000 ms minimum = 54.8255 ms
```

An additional reserve `E` is tested **once** by adding it to that candidate age term and then recomputing the drift pad. The largest integer-nanosecond `E` that still passes is 54,820,017 ns; one more nanosecond leaves 7,999,999,999 ns and fails. Applying each Day55 maximum separately as a hypothetical reserve gives:

| Hypothetical one-time reserve | Remaining after guard | Margin vs 8 s | Arithmetic result |
|---|---:|---:|---|
| 46.515 ms send-callback observation | 8,008.305848 ms | +8.305848 ms | pass |
| 76.850 ms final-guard dispatch observation | 7,977.967815 ms | −22.032185 ms | fail |

These rows are *sensitivity illustrations only*. Send-callback jitter and final-guard dispatch jitter are different quantities, measured in a different runtime and protocol. They must not be summed, treated as per-attempt additive delays, or substituted for a V3-B0 scheduling upper bound. The data do not demonstrate that V3-B0 will incur either delay; equally, they do not justify assuming a smaller delay.

## Protocol and qualification consequence

1. Keep `RTO=80 ms` marked candidate-only. The A=9/B=2 loss-word enumeration proves a conditional delivery result only when a valid request/response completes within its per-attempt RTO; it does not bound timer callback dispatch, `sendto` scheduling, process pauses, or local completion.
2. A V3-B0 pass must separately gate local timing evidence: operation-start age, each attempt's send/response timing, server decision age, client completion age, and actual freshness remaining. Any local scheduling/deadline/window overrun must invalidate the qualification (e.g. a frozen `LOCAL_SCHEDULER_OVERRUN`/`OBSERVATION_WINDOW_MISSED` result), never be reclassified as network loss or absorbed after the fact.
3. Before claiming deterministic timing, either establish and freeze a defensible platform/runtime execution bound that fits the 54.820017 ms arithmetic reserve **with room for all other unmodeled work**, or narrow the claim to conditional conformance on the measured host profile. Finite observed maxima alone are not such a bound.
4. The actual host qualification should measure dispatch/operation-start delay independently on both hosts and under the registered load; then re-run the integer freshness model with those validated reserves. Do not change the 80 ms candidate, observation windows, or acceptance line retroactively to make a run pass.

## Scope and next local action

This audit changes no production schema, interface, preregistration, V2 evidence, or experiment package. It does not decide the separate peer-terminal semantics for PROBE attempt-content collisions. The next local design task is to add an explicit `executionReserveNs`/measurement provenance field to the *candidate timing model* and derive machine-readable pass/fail vectors at the exact MID boundary; this can be completed without selecting the remote-run terminal policy. Any later endpoint or remote validation requires the user to coordinate the Windows client and server as previously instructed.
