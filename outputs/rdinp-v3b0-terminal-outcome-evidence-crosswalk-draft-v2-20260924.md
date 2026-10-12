# RDINP V3-B0 terminal-outcome evidence crosswalk (draft v2)

Date: 2026-09-24  
Status: research crosswalk only; it does not amend or freeze the protocol. This revision clarifies that the RDINP v1.0 draft already defines terminal-decision ownership and the baseline agreement property.

## Three different evidence layers

1. `OPERATION_TERMINAL` is a local measurement-ledger event used to timestamp the end of one operation.
2. `TERMINATE` carries R's authoritative, durable pre-COMMIT failure decision (`TerminalDecision`).
3. A participant's local observation that its peer outcome is unknown is not itself an agreed protocol outcome.

The wire protocol already defines the terminal decision fields and the `TERMINATE_ACK` reference. The unresolved research work is not to invent those message types again: it is to bind their durable endpoint events to local monotonic deadlines, verify cross-endpoint evidence, and establish the missing worst-case processing/network reserves.

## Outcome/evidence crosswalk

| Case | Authority / current normative rule | Evidence for retrospective conformance | If evidence is missing | Resource rule |
|---|---|---|---|---|
| Success (`CONFIRMED`) | R atomically commits and returns `COMMIT_ACK` with `CommitCertificate`; I validates and persists it. | R commit/certificate record; I validated-certificate record; same negotiation, proposal, reservation, and decision digest; both endpoint-local monotonic evidence chains. | A sent ACK is not proof I received it. Retain `COMMITTING` and recover by idempotent COMMIT/STATUS_QUERY; do not fabricate failure. | Once COMMIT is accepted, preserve its decision/resource state. |
| Pre-COMMIT reject (`REJECTED`) | R persists the unique `TerminalDecision` and then emits signed `TERMINATE`; `decidedBy` is R. | R durable decision; I verified receipt and durable write; `TERMINATE_ACK` references the same terminate message, decision ID, and digest; R durable ACK-receipt event. | Report the locally known decision plus `PEER_OUTCOME_UNCONFIRMED` where the peer receipt is absent; no verified bilateral-state claim. | No COMMIT may have been accepted; release tentative reservation before/with the durable terminal decision. |
| Pre-COMMIT abort (`ABORTED`) | I's `ABORT_REQUEST` is a request, not a terminal decision. R decides, releases tentative resources, persists `TerminalDecision`, and sends `TERMINATE`; I stores and ACKs that decision. | Preserve separate request, R decision, I receipt, I ACK, and R ACK-receipt records under one negotiation/decision digest. | Do not call the request itself `ABORTED`. Until authoritative decision evidence arrives, report the local state and uncertainty. | Release only uncommitted/tentative resources under the registered state transition. |
| Pre-COMMIT expiry (`EXPIRED`) | R's persisted `TerminalDecision` is authoritative; a local timer event alone is not that decision. | Signed decision and matching endpoint evidence; registered expiry basis; each endpoint's own monotonic deadline evidence. | A local expiry without matching decision evidence is not verified shared `EXPIRED`. | Expire/release only uncommitted resources, following the lease rule. |
| `ASSUMPTION_BOUND_EXCEEDED` | V3-B0 experiment/qualification outcome; not automatically an RDINP `TerminalDecision`. | Planned fault schedule, raw observed fault counters, operation identity, local states; separately include a signed R decision if the protocol also terminates. | Count as qualification failure; do not convert it into shared `REJECTED` without decision and peer evidence. | Pre-COMMIT follows the registered termination path; post-COMMIT preserves the commit and enters recovery. |
| `LOCAL_SCHEDULER_OVERRUN` / `OBSERVATION_WINDOW_MISSED` | Local runtime/measurement failure classification. | Local monotonic deadline and scheduler/callback/window events. | Not inferred packet loss, protocol rejection, or peer agreement. No finite wall-clock claim if the OS may indefinitely stop scheduling. | Preserve safety state; invoke only a separately bounded recovery policy. |
| `PEER_OUTCOME_UNCONFIRMED` | Local evidence-monitor state, not one of the protocol's signed terminal outcomes. | Missing expected signed decision/receipt/ACK at the local deadline, with the awaited message identity retained. | Never aggregate as `REJECTED`, `EXPIRED`, or agreement. | Do not commit/release solely from an unconfirmed peer outcome; query the durable decision authority. |
| Post-COMMIT assumption breach (`RECOVERY_REQUIRED`) | Current draft forbids COMMITTING→failure-terminal transition after assumption violation. | Existing commit/certificate plus breach and status/reconciliation evidence. | The bounded termination guarantee may be invalidated, while commit safety remains required. | Preserve committed decision/resource state; do not rewrite it as rejection or expiry. |

## Agreement and timing claim boundaries

The current RDINP draft's baseline agreement property is that both honest participants save the same R-issued `TerminalDecision` (or the same commit certificate for success), conditional on its registered assumptions. The implementation conformance claim should therefore be phrased as *matching durable endpoint states verified retrospectively from both evidence sets*. Do not silently strengthen this to “each endpoint knows that the peer stored it”; that is a separate epistemic property and is not established merely by one ACK message.

The v3b0 `OPERATION_TERMINAL` timestamp does not replace `TERMINATE`, `TerminalDecision.decidedAt`, or ACK-receipt evidence. Keep the local measurement event and wire decision under distinct IDs and schemas. `decidedAt` is protocol audit data; it must not be subtracted across hosts or substituted for local monotonic duration measurements.

Register a failure-path time budget separately from successful-response `Rmax`. It must include remaining operation time at finalization start, bounded one-way delivery per control leg, timeout/retry and dispatch scheduling, decision computation, sign/verify, durable writes, worker scheduling, and clock/deadline uncertainty. Missing or unvalidated terms cannot be zero-filled. If an ACK does not arrive by the local deadline, report uncertainty; recovery cannot retroactively make an earlier deadline gate pass.

## Conditional retry-wait worksheet

For the current *synthetic-only* candidate values `B=2`, `RTO=80 ms`, `D=0.1 ms`, and `A=9`, the whole operation deadline budget is 720 ms. If each logical control-message delivery suffers B losses and each retry wait plus dispatch consumes at most `RTO + D`, then:

- R-authoritative REJECT (`TERMINATE`, `TERMINATE_ACK`) consumes at least 320.4 ms in retry waits/dispatch alone, leaving at most 399.6 ms for all successful one-way delivery latency, local processing/persistence/signature work, pre-finalization elapsed time, and uncertainty.
- I-requested ABORT (`ABORT_REQUEST`, `TERMINATE`, `TERMINATE_ACK`) consumes at least 480.6 ms in that component alone, leaving at most 239.4 ms for those unmodeled terms.

These are conditional budget decompositions, not measured bounds or evidence that the paths fit. The one-way delay and local execution terms are presently unregistered/unvalidated; the profile is explicitly `SYNTHETIC_ONLY`.

## Sources reviewed

- `outputs/6g-rdinp-standard-draft-00/draft-rdinp-00.md` §§8–11, 21.2–21.3.
- `outputs/6g-rdinp-standard-draft-00/rdinp-v1.0.schema.json`: `TerminalDecision`, `TerminatePayload`, `TerminateAckPayload`, and `AbortRequestPayload`.
- `outputs/rdinp-v3b0-clock-qualification-v3-preregistration-draft.md`: local scheduler overrun, unconfirmed peer outcome, post-COMMIT assumption breach.
- `outputs/rdinp-v3b0-operation-timing-block-contract-draft-v1-20260924.md`: D11 and separation of protocol/timing claims.

This is a reconciliation artifact, not an approved amendment. D11, numeric failure reserves, and formal host qualification remain open.
