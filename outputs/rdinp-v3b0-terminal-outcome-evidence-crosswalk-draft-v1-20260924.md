# RDINP terminal-outcome evidence crosswalk (draft)

Date: 2026-09-24  
Status: research crosswalk only; it does not amend or freeze the protocol.

## Why this crosswalk is needed

Three different things must not be collapsed into a single word such as “terminal”:

1. `OPERATION_TERMINAL` is a local measurement-ledger event used to timestamp the end of one operation.
2. `TERMINATE` is a protocol message carrying the responder's authoritative, durable failure decision.
3. A participant's local observation that its peer outcome is unknown is not itself an agreed protocol outcome.

The v3b0 clock evaluator can currently check the first item and one local deadline. Deterministic rejection/termination needs the second item, matching evidence at both endpoints, and explicit resource-state rules.

## Outcome/evidence crosswalk

| Case | Authoritative event / owner | Minimum evidence for a local result | What may be claimed | Resource rule |
|---|---|---|---|---|
| Success (`CONFIRMED`) | Responder R persists the unique COMMIT decision and returns `COMMIT_ACK` with `CommitCertificate`; initiator I validates and persists it | R's commit record/certificate; I's validated certificate record; equal negotiation/decision digest; endpoint-local timestamps | A verified pair of matching durable endpoint states. A sent ACK alone is not proof that I received it. | Once COMMIT is accepted, preserve the committed decision; do not convert it to rejection on a later assumption breach. |
| Pre-COMMIT reject (`REJECTED`) | R persists `TerminalDecision`, then sends signed `TERMINATE` | R's decision ID/digest/reason/state; I's verified receipt and durable write; `TERMINATE_ACK` naming the same decision; R's durable ACK-receipt record for a retrospectively verified bilateral state | If any required peer evidence is absent, report the known local decision and `PEER_OUTCOME_UNCONFIRMED`; do not claim verified bilateral agreement. | No COMMIT may have been accepted; release any tentative reservation before/with the durable terminal decision. |
| Pre-COMMIT abort (`ABORTED`) | I's `ABORT_REQUEST` is only a request; R decides and persists the terminal outcome | Same decision binding and acknowledgment chain as reject; request and decision must remain distinct events | `ABORT_REQUEST` alone is nonterminal. Claim `ABORTED` only from R's authoritative decision; bilateral evidence still required for an agreement claim. | R releases tentative resources before emitting the authoritative terminal decision. |
| Pre-COMMIT expiry (`EXPIRED`) | R persists an expiry decision before `TERMINATE` | Same signed decision/receipt/ack evidence, plus the registered expiry basis and endpoint-local deadline evidence | A local timer firing is not, by itself, evidence that both participants reached `EXPIRED`. | May release only uncommitted/tentative resources under the registered lease rules. |
| Assumption violation (`ASSUMPTION_BOUND_EXCEEDED`) | Qualification/experiment oracle; not automatically a protocol decision | Fault schedule, observed fault counters, operation identity, local state, and any separate R-authoritative `TERMINATE` if the protocol also rejects | It is a qualification failure. Do not relabel it as shared `REJECTED` unless the protocol decision and peer evidence independently support that result. | Pre-COMMIT behavior follows the registered termination path; post-COMMIT preserve the committed decision and enter recovery. |
| Local execution overrun (`LOCAL_SCHEDULER_OVERRUN`, `OBSERVATION_WINDOW_MISSED`) | Local runtime/measurement oracle | Local monotonic deadline, callback/worker event, missed window, and runtime identity | Local execution failure, not inferred packet loss and not bilateral rejection. If the OS may stop scheduling indefinitely, no arbitrary finite wall-clock termination guarantee follows. | Keep safety state unchanged; invoke only the pre-registered bounded recovery/termination policy. |
| Peer outcome unknown (`PEER_OUTCOME_UNCONFIRMED`) | Local endpoint's evidence monitor | The expected signed decision/ack/receipt was not observed by its local deadline; preserve missing-evidence identity | This is explicitly not agreement, `REJECTED`, or `EXPIRED`. | Do not release or commit based only on an unconfirmed peer outcome; reconcile the durable authority state. |
| Post-COMMIT assumption breach (`RECOVERY_REQUIRED`) | Durable COMMIT authority and reconciliation procedure | Existing COMMIT/certificate plus breach event and status-query/reconciliation records | Safety state remains the committed decision; the bounded-termination guarantee may be invalidated. | Preserve committed resource/decision state; never rewrite it as pre-COMMIT rejection or expiry. |

## Deadline and agreement semantics to resolve before freezing

- Define whether “deterministic agreement” means (a) both endpoints durably store the same decision, verified retrospectively from both ledgers, or (b) each endpoint also knows the peer stored it. The latter is a stronger epistemic claim and requires a separately specified acknowledgment/recovery model; do not imply it from one `TERMINATE_ACK` send.
- Register a failure-path deadline budget separately from successful-response `Rmax`. It must account for loss/retry allowance, timeout callback and retry-dispatch lag, decision computation, signature verification/signing, durable persistence, `TERMINATE` delivery, initiator persistence, `TERMINATE_ACK` delivery, responder persistence, and a safety reserve. Every local component needs a measured or justified bound; missing values cannot be zero-filled.
- Use each endpoint's own monotonic clock for local event order and durations. Never subtract unrelated client/server monotonic timestamps. Any cross-host deadline statement must bind a clock-calibration/age certificate and the registered uncertainty allowance.
- The local measurement `OPERATION_TERMINAL` and the protocol `TERMINATE` message need separate IDs and schema fields. One cannot stand in for the other.
- If the final message/ack is absent at the local deadline, expose a structured unresolved state rather than manufacturing common rejection. Recovery via persisted `STATUS_QUERY` may be separately bounded, but cannot retroactively make an earlier deadline gate pass.

## Source alignment

This crosswalk is consistent with the current draft's rules that `ABORT_REQUEST` is nonterminal, R owns the durable pre-COMMIT termination decision, I acknowledges the same decision, and a participant in `COMMITTING` cannot transition to a failure terminal state. The v3b0 preregistration draft separately says that an unconfirmed terminal message yields `PEER_OUTCOME_UNCONFIRMED`, and that post-COMMIT assumption violations retain the commit and enter `RECOVERY_REQUIRED`.

Sources reviewed: `outputs/6g-rdinp-standard-draft-00/draft-rdinp-00.md` §§8–11; `outputs/rdinp-v3b0-clock-qualification-v3-preregistration-draft.md` (failure/overrun and assumption-bound clauses); `outputs/rdinp-v3b0-operation-timing-block-contract-draft-v1-20260924.md` (D11 and timing-claim separation).

This is a reconciliation artifact, not an approved amendment. It does not choose D11, define numerical failure reserves, or authorize a formal run.
