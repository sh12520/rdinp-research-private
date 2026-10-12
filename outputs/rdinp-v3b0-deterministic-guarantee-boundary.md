# RDINP V3-B0: conditional guarantee boundary (design note)

Date: 2026-09-23  
Status: local reasoning aid; not a frozen protocol clause, formal proof of production code, or experiment result.

## Keep four claims separate

| Claim | What can be claimed | Required assumptions/evidence | What does not follow |
|---|---|---|---|
| Logical-operation delivery | For one stop-and-wait request/ACK operation, the B=2 directional burst-loss model has no unfulfilled loss-word pair at A=9; A=8 retains a counterexample. | Each direction has at most two consecutive losses for this operation; every valid delivered request is processed; a matching response is returned strictly before the attempt's RTO; duplicate requests are idempotent; the sender can issue its registered attempts. | No guarantee for arbitrary delay, partition, process crash, unbounded OS scheduling, or an implementation that changes retry/identity rules. |
| Local fail-closed outcome | An endpoint can record one local terminal result and never extend the fixed operation deadline when it detects a conflict, timeout, or timing-window miss. | Correct local monotonic clock use; deadline/terminal latch implementation; bounded persistence/decision path; explicit late-message rule. | A local timeout does not prove the remote endpoint recorded the same outcome. A process that is never scheduled cannot execute its timeout handler by a wall-clock deadline. |
| Shared semantic outcome | Both endpoints can record the same accepted/rejected operation key and reason when the registered request/response assumptions hold and the terminal exchange is acknowledged. | All assumptions for logical delivery plus matching reject/finish ACK, durable idempotency, and cross-layer evidence agreeing on identity and reason. | No shared agreement under arbitrary partition merely because both local timers expire. Outside the communication envelope, record `PEER_OUTCOME_UNCONFIRMED`. |
| Freshness / time qualification | Each endpoint can independently enforce its own monotonic age, expiry, and minimum-remaining-validity gates under a declared relative-drift profile. | Correct local issuance anchors; validated clock-rate profile; actual operation-start, server-decision, and client-completion evidence; all local timing reserves included or violations rejected. | No cross-host subtraction of monotonic timestamps; no UTC accuracy claim; no guarantee that an ordinary host meets the candidate 80 ms RTO or 25 ms start window without evidence. |

## Conditional single-operation statement

Let `B=2`, `A=(B+1)^2=9`, and let a logical operation be stop-and-wait under a fixed key. Assume (i) in each direction at most B consecutive operation datagrams are lost, (ii) each delivered valid request is processed idempotently, (iii) a registered upper bound `D` applies to every one of the eight intervals from a retry attempt's RTO expiry to the next attempt's successful `sendto` return, (iv) the full successful response path from actual `sendto` return to client acceptance has upper bound `Rmax`, (v) `8×(RTO+D)+Rmax < 9×RTO` (equivalently `8×D+Rmax < RTO`), and (vi) the sender enforces the corresponding residual-budget check at each attempt. The operation deadline remains fixed at first successful `sendto` return plus `A×RTO`; each attempt's response deadline is `min(sendtoReturn + RTO, operationDeadline)`, and a matching response must arrive strictly before both. Under those assumptions, the finite loss-word model guarantees a matching response in at most A attempts before the fixed deadline.

The saved model result has 10,812 legal request/response loss-word pairs at A=9 and zero unfulfilled pairs; at A=8 it has one counterexample (`LLDLLDLL` requests with the two responses lost). This is an exhaustive result for that finite loss-word abstraction, not an implementation proof. The timely-response premise includes the complete request/processing/response path as observed by the requesting endpoint; it is stronger than merely saying “at most two packets are dropped.” Critically, `Rmax < RTO` without a quantitative positive slack does not establish a positive retry-dispatch bound `D`: on the registered worst trace, requests 3, 6, and 9 are delivered and responses 3 and 6 are lost, so attempt 9 follows eight retry-dispatch transitions. The exact completion time is `8×(RTO+D)+Rmax`, so with a fixed deadline of `9×RTO` the correct condition is `8×D+Rmax<RTO` (equivalently, `8×D<RTO−Rmax`); it is not `8×D+Rmax<9×RTO`. If the final response may take `RTO−1 ns`, any `D=1 ns` per transition completes 7 ns after the fixed deadline. For attempt `j` after its `sendto` succeeds, the residual budget must be strictly greater than `(A−j)×(RTO+D)+Rmax`; before dispatching retry `j`, reserve the current transition's `D` as well. It is not necessary to leave a full RTO for attempt 9: if the final attempt has less than RTO but more than Rmax before the immutable operation deadline, the bounded response can still succeed; the global deadline wins if the response does not. The exact integer and per-attempt budget sensitivity is recorded in `outputs/rdinp-v3b0-clock-qualification-v3-retry-dispatch-slack-check-v3-20260923.json`.

The follow-on [timed loss-composition audit](rdinp-v3b0-clock-qualification-v3-timed-loss-composition-note-20260923.md) enumerates all 10,812 A=9 loss pairs and 250,778 ACK-identity mapping occurrences. Under the synthetic interior point `RTO=80 ms`, `D=100 μs`, `Rmax=70 ms`, every mapping completes before both strict cutoffs, with 9.2 ms worst deadline margin; at `D=125 μs`, `Rmax=79 ms`, 80 mappings reach the fixed deadline exactly and are rejected. These are conditional arithmetic results only: neither `D` nor `Rmax` has been qualified on the Windows/server hosts, so no deployable timing profile follows.

## Deadline and terminal semantics outside the envelope

Use two layers of terminal state:

1. **Local terminal:** `DEADLINE_EXCEEDED`, `LOCAL_SCHEDULER_OVERRUN`, `OBSERVATION_WINDOW_MISSED`, or a protocol-specific rejection is latched locally once. Retries, duplicate ACKs, and late packets cannot rewrite it.
2. **Peer-confirmed semantic terminal:** accepted only after a matching terminal ACK binds the same run/trial/logical-operation key and reason. If the deadline expires without that ACK, preserve the local result and additionally classify the peer outcome as `PEER_OUTCOME_UNCONFIRMED`; do not claim bilateral rejection.

If the study's claim requires every failure to end in *both* endpoints knowing the same result by a fixed wall-clock deadline, then bounded loss/RTT and host scheduling assumptions are part of the theorem, not implementation details. Under arbitrary message delay or arbitrary process suspension, a timeout is only local evidence; it cannot establish that the other endpoint received the rejection.

## Evidence boundary for the candidate 80 ms profile

The current V3-B0 MID model uses target age 1,000 ms, a candidate 25 ms operation-start window, A=9, candidate RTO=80 ms, relative drift 100,000 ppb, and a 200 ms freshness guard. It gives 8,054.8255 ms remaining validity, 54.8255 ms over the 8 s threshold. The separate [Day55 sensitivity audit](rdinp-v3b0-day55-scheduler-sensitivity-audit.md) establishes that saved local user-space runs can have appreciable callback jitter, while explicitly not transferring those measurements as V3-B0 bounds.

Therefore:

- `J=25 ms` is a candidate age-window input, not an OS scheduling guarantee.
- `RTO=80 ms` is a candidate end-to-end operation timeout, not a bound on arbitrary local timer dispatch.
- Any observed deadline/window/dispatch overrun invalidates the qualification; it does not earn a larger timeout or a retroactive retry.
- A deterministic wall-clock termination claim needs an explicit qualified-host scheduling/execution bound. If the platform does not supply one, the defensible claim is conditional conformance under the registered observed host profile, with fail-closed invalidation outside it.

“Registered observed host profile” still needs a claim-strength label. With a general-purpose OS and finite samples, the honest alternative is a **statistical operating-domain qualification** (specified p, confidence, operation/host/load strata, and independent sampling unit), not a deterministic D/Rmax bound. The prospective sample-size and reporting design is in `outputs/rdinp-v3b0-clock-qualification-v3-runtime-timing-statistical-plan-v1-20260923.md`; its profile-provenance fields and operating-domain targets have not been frozen, and the current V9 profile remains synthetic-only. No finite observed maximum may be inserted into the conditional theorem as a platform WCET.

## Design decisions still needed

1. Choose PROBE same-attempt content-collision semantics and whether the peer must learn the exact rejection reason before trial finish. Existing candidate options are documented in `outputs/rdinp-v3b0-clock-qualification-v3-freeze-blockers.md`.
2. Decide whether V3-B0 claims only conditional host-profile conformance or requires a platform with a defensible execution bound.
3. Freeze how timing evidence distinguishes target-window miss, local scheduler overrun, operation timeout, and unconfirmed peer outcome; add the chosen statuses to the appropriate local-evidence schema and semantic validator before any new formal host run.
