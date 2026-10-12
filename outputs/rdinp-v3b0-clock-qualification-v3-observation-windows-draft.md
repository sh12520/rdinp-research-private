# RDINP V3-B0.1 observation-age windows — draft

Date: 2026-09-23  
Status: arithmetic candidate only; not frozen and not endpoint-tested.

This note closes one design omission found in the V3 preregistration draft: the plan named lifecycle target ages but did not state the admissible actual-age windows. It turns those targets into candidate gates and recomputes the trial/retention budgets. It does not qualify the 80-ms RTO, the clock-drift profile, either endpoint, or the network.

## Candidate parameters

| Parameter | Candidate | Meaning |
|---|---:|---|
| Certificate validity | 10,000 ms | Existing V3-B profile; unchanged |
| Minimum remaining validity at MID | 8,000 ms | Existing V3-B admission threshold; unchanged |
| Directional consecutive-loss bound `B` | 2 | Per operation and per direction; stop-and-wait only |
| Maximum attempts `A` | 9 | `(B+1)^2`, under the timely-round-trip assumption |
| Activation/lifecycle RTO | 80 ms | Candidate, not measured or frozen |
| Lifecycle operation bound | 720 ms | `A × RTO` |
| Maximum activation `sendto` return delay | 25 ms | Candidate cap from activation intent anchor to first successful `sendto` return |
| Maximum client observation operation-start delay | 25 ms | Candidate cap from target age to first successful `sendto` return |
| Pairwise monotonic-rate difference `rho` | 100,000 ppb | Candidate profile; requires independent measurement/qualification |
| Freshness guard | 200 ms | Reserved before checking remaining-validity thresholds |
| Expiry-confirmation guard | 200 ms | Required beyond certificate expiry for POST_EXPIRY |

With the 25-ms send window included, the largest integer lifecycle RTO that merely satisfies the MID arithmetic inequality is 86 ms; 87 ms is the first failing integer (MID margin at 86 ms is only 0.8201 ms). This is a mathematical ceiling, not an operating recommendation. The 80-ms candidate retains 54.8255 ms after the 25-ms send window and remains subject to the actual-path timing gate.

The 25-ms scheduling window is a pre-registered *candidate limit*, not a claim about either operating system. V2 Attempt 3's observed maximum send jitter was 184,702 ns, but that single run failed capture qualification and cannot establish a future bound. The window must be enforced and reported by both implementations; it must not be widened after seeing a formal run.

## Timestamp contract

1. The client activation intent anchor is sampled from its monotonic clock immediately before the first `B0_CANDIDATE_ACTIVATE` `sendto`. `operationStartMono` is sampled immediately after that first `sendto` returns successfully; it must be no more than 25 ms after the activation intent anchor. The fixed operation deadline is then `operationStartMono + 9×80 ms`, so the candidate client-age-at-ACK bound is 745 ms. Retries reuse the same activation identity and intent anchor. The server issuance anchor is the server monotonic timestamp sampled when it first accepts that logical activation request. A replay returns the cached original anchor; it cannot issue a second certificate.
2. For each lifecycle observation, the client waits until its local age is at least the registered target, samples `clientObservationSendIntentMonoNs` immediately before the first `sendto`, and samples `clientOperationStartMonoNs` immediately after that first `sendto` returns successfully. The first intent timestamp maps to the serialized `clientNowMonotonicNs` and remains fixed across retries; individual retry send-intent/return times are local evidence only. The operation-start timestamp is the RTO/deadline origin and must satisfy `[target, target + 25 ms]`; a blocking/slow `sendto` therefore consumes the same fixed window instead of being invisible to the budget. Semantic identity and the observation request's original anchors remain unchanged. An operation start outside the window is `OBSERVATION_WINDOW_MISSED`.
3. The server samples `serverDecisionMonoNs` on first receipt, before oracle evaluation. It caches that timestamp and the result under the observation ID; duplicate requests do not move the decision time or increment the semantic observation count.
4. The client samples `clientCompletionMonoNs` after receiving and validating the matching ACK's identity, digest/status and `responseToAttempt`, at the point the response is accepted for the logical operation and before any next-phase work. The attempt/global deadline check uses this local acceptance timestamp; an ACK exactly at either cutoff is late. If raw socket-delivery time is collected separately for diagnosis, it does not replace this completion point. The client intent/start/completion ages are computed only using the client monotonic clock; server decision age uses only the server clock. No validator subtracts Windows monotonic time from Linux monotonic time.
5. RTO and the operation deadline also use only the sending host's monotonic clock. The fixed deadline is first successful-send time plus `9 × 80 ms`; each attempt's response deadline is `min(sendtoReturn + RTO, operationDeadline)`. Retries, duplicated packets, and ACK processing do not extend either deadline. An ACK accepted exactly at or after the per-attempt or absolute deadline cannot revive the operation; the absolute deadline takes precedence if it occurs first.

## Minimum evidence contract for an implementation

The lifecycle client evidence record must bind the full run/trial/probe/candidate identity, both boot IDs, `observationId ∈ {MID, PRE_EXPIRY, POST_EXPIRY}`, and `observationRequestId`; preserve the plan's `targetAgeNs`; and record the client certificate activation-intent wall/monotonic anchors, first lifecycle send intent, first successful `sendto` return (`operationStartMonoNs`), every retry's local send/return times, the matching ACK acceptance time, `responseToAttempt`, fixed deadline, and final local outcome. The separate ISSUE checkpoint is bound to candidate activation/ACK evidence and has no lifecycle `observationRequestId`. `clientNowMonotonicNs` on the wire is the first logical send-intent anchor and stays unchanged on retries. Store all nanosecond values as decimal strings; calculate ages from those values using integer arithmetic only.

The server evidence record must bind the same identity and request ID, server boot ID, server issuance wall/monotonic anchors, first-receive/decision wall/monotonic timestamps, decision flags/code, and the immutable idempotent result identity. A duplicate `observationRequestId` must return the original decision timestamp and semantic result; it may not increment the semantic observation count or move the age. The serialized ACK's `serverNowMonotonicNs` and `serverNowWallNs` must equal the first decision anchors in that record.

The offline verifier joins records only by the complete identity and request ID. It computes client intent/start/completion ages solely on the client clock and server decision age solely on the server clock. It must not subtract Linux monotonic timestamps from Windows monotonic timestamps or infer one host's age from the other. Validation order is fixed: exact identity/cardinality and decimal-integer parsing; local monotonic order; intent/start window and successful-send evidence; strict absolute operation deadline and observed `responseToAttempt`; server-age envelope under the frozen candidate profile; then phase-specific client and server policy gates. A failure invalidates the observation/trial even if the business decision code happens to match the expected phase. `LOCAL_SEND_FAILED` and `SERVER_AGE_OUTSIDE_ENVELOPE` are verifier diagnostics, not wire reason enum members; where a protocol response is required, the endpoint maps the underlying violation to the frozen reason/decision enums without inventing a new code.

The closed host-local record shape is drafted in `outputs/rdinp-v3b0-clock-qualification-v3-observation-age-evidence.schema.json` and covers MID/PRE_EXPIRY/POST_EXPIRY; ISSUE is local activation evidence, not a lifecycle RPC, and belongs in activation evidence. The local validator `outputs/validate_rdinp_v3b0_observation_age_evidence_schema.py` checked the Draft 2020-12 schema, two positive role-specific examples, nine schema-negative mutations, five positive client/server pairs (three lifecycle phases, a bounded retry, and the attempt-9 response-at-deadline boundary), and seventeen semantic pair-negative mutations; the latest result is `outputs/rdinp-v3b0-clock-qualification-v3-observation-age-evidence-schema-check-v8-20260923.json` (with input hashes and the shared candidate profile). It derives local client ages, the server-age envelope and phase policy from paired records without cross-host monotonic subtraction, and checks fixed client wall/monotonic retry anchors, the ≤2-ms per-host wall/monotonic age-divergence candidate, first-successful-send operation start, the per-attempt cutoff `min(sendtoReturn+RTO,operationDeadline)`, immutable server replay anchors, and response-to-attempt linkage. It no longer requires a full RTO to remain for every attempt; the separate timing proof still requires registered bounds `D=maxRetryDispatchLagNs`, `Rmax=maxSuccessfulResponseLatencyNs` satisfying `8×D+Rmax<RTO` and the per-attempt residual-budget gate. Those caps and sources are not yet frozen, so synthetic success does not qualify runtime timing. The summary caps response events at 64; exceeding that instrumentation cap invalidates the evidence record and is not a claim that packet duplication is bounded by the network. These checks establish only draft evidence shape and synthetic pair rules, not that either endpoint emits them.

For target `T`, maximum send jitter `J`, attempt bound `A`, RTO `R`, and relative drift `rho`, the candidate bounds are:

```text
clientOperationStartAge ∈ [T, T + J]
clientCompletionAgeUpper ≤ T + J + A×R
serverDecisionAgeLower = max(0, T − (activationSendtoDelay + A×R) − ceil(T×rho/1e9))
serverDecisionAgeUpper = T + J + A×R + ceil((T + J + A×R)×rho/1e9)
```

All ages in the equations are integer nanoseconds. `ceil` is integer ceiling, never floating-point rounding. The lower/upper server interval conservatively includes the maximum client/server issuance-anchor separation allowed by the activation operation and the pairwise drift allowance.

## Candidate windows and margins

| Observation | Client operation-start-age window | Client completion upper bound | Server decision-age window | Policy check |
|---|---:|---:|---:|---|
| ISSUE / activation ACK | Client age ≤745 ms; server anchor is established on first accepted activation | ≤745 ms | Each endpoint checks its own locally derived issue age | After 200-ms guard, remaining-validity lower bound is 9,054.9255 ms |
| MID | 1,000–1,025 ms | 1,745 ms | 254.900–1,745.1745 ms | Remaining after 200-ms guard ≥8,054.8255 ms; margin over 8,000 ms is 54.8255 ms |
| PRE_EXPIRY | 7,000–7,025 ms | 7,745 ms | 6,254.300–7,745.7745 ms | Remaining after 200-ms guard ≥2,054.2255 ms; still temporally valid |
| POST_EXPIRY | 11,000–11,025 ms | 11,745 ms | 10,253.900–11,746.1745 ms | Minimum server age is 53.900 ms beyond 10,000-ms validity plus 200-ms expiry guard |

The schedule is serial and arithmetically feasible under the candidate activation age bound (745 ms) and 720-ms fixed lifecycle operation deadline: ISSUE completes by 745 ms, MID by 1,745 ms, PRE_EXPIRY by 7,745 ms, and POST_EXPIRY by 11,745 ms. No observation window overlaps the deadline cap of its predecessor. These are schedule caps, not a successful-completion guarantee unless message-class `D` and `Rmax` satisfy the retry-composition inequality; any added deadline reserve must be included in these age and phase budgets before preregistration freeze.

## Recomputed deadlines

The pre-activation phase sum remains 159,870 ms. Adding the latest POST_EXPIRY completion, TRIAL_FINISH (2,250 ms), and shared processing/cleanup guard (1,000 ms) gives:

```text
159,870 + 11,745 + 2,250 + 1,000 = 174,865 ms
```

Against the 190,000-ms candidate trial deadline, arithmetic margin is 15,135 ms. Candidate state retention from server COMMIT acceptance is now conservatively:

```text
COMMIT/RESULT 2,250 + download 40,500 + rounded server-age upper 11,747
+ TRIAL_FINISH 2,250 + shared guard 1,000 = 57,747 ms
```

The 60,000-ms retention candidate has 2,253 ms arithmetic margin. Transfer TTL candidates remain 62,000 ms for evidence upload and 42,000 ms for candidate download (rounded upward to a whole second). These calculations do not validate cleanup scheduling, local blueprint-validation cost, disk commit, or runner teardown; those must fit the shared 1,000-ms guard or receive separate budget.

## Machine-check result and limits

The arithmetic source is `outputs/rdinp-v3b0-clock-qualification-v3-timing-budget.py`; the current machine-readable output is `outputs/rdinp-v3b0-clock-qualification-v3-observation-window-model-result-v3-20260923.json` (it supersedes the earlier same-day snapshots). The script fails if any serial window, freshness, expiry, RTO-boundary, trial-deadline, or retention candidate check fails. Current result is `DRAFT_ARITHMETIC_ONLY_NOT_FROZEN_NOT_TESTED` with all nine arithmetic checks true.

A separate trace-gate reference checker is `outputs/verify_rdinp_v3b0_observation_age_vectors.py`, driven by `outputs/rdinp-v3b0-clock-qualification-v3-observation-age-gate-vectors-20260923.json`. Its 11 synthetic cases pass locally; case IDs, shared candidate profile, and input/tool hashes are recorded in `outputs/rdinp-v3b0-clock-qualification-v3-observation-age-gate-vectors-result-v2-20260923.json`. Cases cover inclusive age-window edges, a sendto return one nanosecond beyond the window, the strict absolute-deadline boundary, monotonic-order failures, and server-age envelope edges. This verifies only the reference predicate against its fixtures; it does not test either endpoint, serialized evidence, loss behavior, or the cross-host capture runner.

Still required before freezing: confirm that the V3-B MID condition really requires the 8,000-ms remainder after the 200-ms guard; test timestamp placement and actual-age calculations in both client and server implementations; run the Python vector check on the server runtime; measure the pairwise drift profile; and show endpoint logs/semantic verifier enforce every window. Any RTO, drift, target-age, or jitter-cap change requires regenerating these values and the preregistered plan before the run.
