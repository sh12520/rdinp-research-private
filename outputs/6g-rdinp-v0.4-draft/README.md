# 6G-RDINP V0.4 Draft — Deterministic negotiation, atomic bundles and certified recovery

This draft adds a signed persistent Profile control plane, Profile-derived OFFER windows, atomic resource bundles, and deadline-certified recovery for independent resource agents while preserving V0.3 negotiation pinning.

Contents:

- `composition-core/` — Day60-evidence-backed RDINP V0.4 deterministic composition candidate: normative state machine, Profile, messages, terminal states, errors, OpenAPI and executable conformance checks;
- `PROFILE生命周期与漂移处理规范_V0.4草案.md` — lifecycle semantics and invariants;
- `OFFER窗口状态转移矩阵_V0.4.csv` — guards, state changes and resource side effects;
- `profile-control.schema.json` — three control-message schemas;
- `profile-control-error.schema.json` — machine-verifiable error response;
- `negotiation-offer.schema.json` and `negotiation-offer-receipt.schema.json` — signed OFFER derivation evidence and receipt;
- `openapi.yaml` — Profile-control and OFFER HTTP bindings;
- `reference/profile_lifecycle.py` — SQLite executable model;
- `reference/offer_window.py` — deterministic OFFER construction and semantic validation;
- `reference/test_profile_lifecycle.py` — lifecycle property regression;
- `reference/scenario-output/` — generated control messages and state traces.
- `formal/RDINP_ProfileLifecycle.tla` — Profile lifecycle TLA+ model;
- `formal/Test-ProfileLifecycleFormal.ps1` — one positive and four negative formal-regression cases.
- `formal-combined/` — bounded wireless timing plus Profile lifecycle TLA+ model.
- `conformance/` — Schema/OpenAPI/reference-implementation consistency vectors and tests.
- `experiments/day23/` — 324-Profile deterministic timing-boundary sweep and evidence bundle.
- `experiments/day24/` — concurrent resource contention, bounded capacity change and `REVOKE_PENDING` ablation.
- `security/` — Day-25 RFC 8785 JCS, real detached JWS/COSE signatures, public vectors and timing/wire benchmark.
- `experiments/day26/` — 2,916-Profile security-inclusive timing and message-size boundary scan.
- `experiments/day27/` — multi-resource atomic-bundle mechanism comparison and paired evidence bundle.
- `experiments/day28/` — independent-resource-agent coordinator-crash and deadline-certified 2PC study.
- `experiments/day29/` — three-replica promise/accept/learn decision-log fault matrix.
- `experiments/day30/` — real multiprocess replica/coordinator crashes and localhost RPC recovery.
- `formal-distributed/` — Day-31 DB-C2PC safety, five-logical-phase recovery and no-quorum liveness TLA+ model.
- `experiments/day32/` — TLA+ action-to-RPC/SQLite refinement map, executable obligations and LEARN quorum-evidence hardening.
- `experiments/day33/` — signed, persistent and offline-verifiable ACCEPT quorum receipts with tamper/replay vectors.
- `experiments/day34/` — equal-security JWS/COSE/compact-CBOR receipt size, fragmentation and processing comparison.
- `experiments/day35/` — 2,916-Profile field/quorum/fragment boundary grid with executable equality and plus-one guards.
- `experiments/day36/` — 6,912-Profile proof-delivery/recovery timing composition with deadline and loss-assumption boundaries.
- `experiments/day37/` — 1,512 discrete-event fragment/ACK trajectories validating bounded completion, deduplication and fail-closed termination.
- `experiments/day38/` — 1,296-Profile, four-mechanism proof-transport Pareto comparison and deterministic selector.
- `experiments/day39/` — 19,008 multi-mechanism event executions closing the ACK/NACK feedback-recovery timing gap.
- `experiments/day40/` — 7,776 paired legacy/corrected selections quantifying unsafe admission, mode switching and wire cost.
- `experiments/day41/` — 1,902 selection-reservation state-machine scenarios over all 317 feedback-induced mode switches.
- `experiments/day42/` — 30,432 end-to-end negotiation timelines composing directional bounds, reselection, commit races and terminal guards.
- `experiments/day43/` — 120 real two-process localhost RPC executions with independent SQLite recovery, reordering, clock and reachability faults.
- `experiments/day44/` — 120 real three-process coordinator/two-resource RPC executions with persistent 2PC crash recovery and atomic terminal evidence.
- `experiments/day45/` — 120 five-process executions joining a three-replica signed decision proof to two independent resource agents.
- `experiments/day46/` — 5,760 analytical boundary executions composing quorum, proof delivery and single-crash recovery into one certified deadline.
- `experiments/day47/` — 5,760 primitive-event trajectories refining all message, fragment, persistence and restart terms of the certified deadline.
- `experiments/day48/` — 3,456 paired mechanism ablations with six deterministic minimal counterexamples supporting formula necessity.
- `experiments/day49/` — generated first-stage interface registry, nine freeze gates and a remediation audit of 11 pre-freeze issues.
- `experiments/day50/` — independent Node.js client and 464 cross-runtime timing, signature, resource-side-effect and error-routing checks.
- `experiments/day51/` — real loopback HTTP/TCP process boundary with 160 duplicate, reorder, response-loss and partial-body fault trials.
- `experiments/day52/` — independent loopback reverse proxy with 240 bounded/B+1 logical request- and response-loss trials.
- `experiments/day53/` — 144 real UDP datagram trials separating semantic safety from an unresolved loss-detection timer bound.
- `experiments/day54/` — three-option retry-timer decision, 12 boundary vectors and five constructive counterexamples selecting an absolute schedule candidate.
- `experiments/day55/` — persistent-socket absolute UDP scheduler: 176/176 safety checks, 168/176 exact wall-clock outcomes, and a blocked local-dispatch-bound gate.
- `experiments/day56/` — TLA+ timer/network refinement with three local dispatch bounds, four positive models, three targeted counterexamples and 432 formula boundaries.
- `experiments/day57/` — remote Ubuntu three-namespace/netem/connbytes/tcpdump baseline with 5/5 content-valid evidence, 4 captured packets, zero kernel capture drops and a 10.323175 ms empty-path RTT.
- `experiments/day58/` — server-only kernel B/B+1 study. The calibrated v3 formal matrix completed once with 36/36 valid trials: all 18 in-bound cases reached `RESPONSE_ACCEPTED`, all 18 B+1 cases reached `ASSUMPTION_BOUND_EXCEEDED`, and the aggregate packet oracle matched 180/180 with zero kernel capture drops. The claim is restricted to the frozen host, topology, timing contract and `B={0,1,2}`.
- `experiments/day58/analysis-output-v2-invalid/` — strict offline analysis of the single v2 run: 3 validator false negatives corrected, 6 injector-invalid trials isolated, 30/36 intended-condition trials valid, and no attributable protocol-semantic failure.
- `experiments/day58/v3-calibration/` — 24-trial server-only calibration gate for the replacement `xt_limit` initial-burst injector; v1 exposed a `1/day × burst=2` numeric-range incompatibility before protocol testing, and v2 now probes all bursts up front with a one-token-per-hour refill.
- `experiments/day58/analysis-output-v3-protocol/` — reproducible strict analysis bundle, trial/cell tables and four figures for the formal v3 matrix.
- `experiments/day59/` — completed 12-trial resource-aware semantics baseline with atomic SQLite reservations, resource-epoch transitions and deliberate request/commit replay: 12/12 semantic and resource gates passed, terminal outcomes matched all four frozen scenarios, and aggregate packet evidence was 144/144 with zero kernel drops.
- `experiments/day60/` — completed formal kernel composition matrix: 72/72 trials valid, 648/648 expected PCAP records, 108/108 injected fault drops, zero capture drops, and the exact preregistered terminal/resource distributions. The result supports the frozen single-host Linux namespace, timing and fault model; it is not yet a cross-host clock claim.
- `resource-bundle*.schema.json` — atomic resource-vector request, reservation and receipt contracts.
- `prepare-vote*.schema.json`, `decision-query.schema.json` and `decision-certificate.schema.json` — distributed vote, recovery-query and durable-decision contracts.
- `replicated-decision-record.schema.json` — quorum-evidenced CHOSEN decision record.
- `accept-receipt.schema.json` and `replica-rpc.openapi.yaml` — signed ACCEPT proof and internal replica RPC binding.
- `accept-receipt-compact.cddl` and `replica-proof-budget.schema.json` — constrained receipt encoding and negotiated wire/fragment gates.
- `replica-proof-timing*.schema.json` and `proof-timing.openapi.yaml` — stop-and-wait timing contract and admission result binding.
- `fragment-transport-trace.schema.json` — machine-verifiable execution evidence for bounded and assumption-breaching fragment trajectories.
- `proof-transport-selection*.schema.json` and `proof-transport-selection.openapi.yaml` — normalized ARQ/FEC comparison request, selection result and HTTP binding.
- `proof-transport-execution-*.schema.json` and `proof-transport-runtime.openapi.yaml` — corrected execution Profile, terminal trace and runtime evidence binding.
- `feedback-aware-transport-selection*.schema.json` and matching OpenAPI — feedback-bound-aware deterministic reselection interface.
- `transport-reservation*.schema.json`, `transport-commit-request.schema.json` and matching OpenAPI — Profile-versioned selection reservation, fencing and terminal-mode freeze.
- `reference/selection_reservation.py` — transactional selection/resource binding ledger with idempotent Profile reselection.
- `reference/negotiation_timeline.py` — discrete-event PROPOSE/OFFER/RESELECT/COMMIT composition model.
- `negotiation-terminal-trace.schema.json` and `negotiation-timeline.openapi.yaml` — machine-verifiable terminal safety evidence and retrieval binding.
- `agent-persistent-state.schema.json` and `agent-recovery.openapi.yaml` — durable per-agent recovery state and query binding.
- `multi-resource-terminal-evidence.schema.json` and `multi-resource-terminal.openapi.yaml` — coordinator decision and two-resource atomic terminal evidence.
- `replicated-resource-terminal-evidence.schema.json` and `replicated-resource.openapi.yaml` — signed replica-quorum proof, resource application and joint terminal evidence.
- `replicated-resource-timing-*.schema.json` and `replicated-resource-timing.openapi.yaml` — deterministic three-path deadline Profile, execution evidence and admission binding.
- `replicated-resource-event-trace.schema.json` — ordered formula-to-event refinement evidence with closed-deadline and assumption-breach semantics.
- `protocol-registry-v0.4-draft.json` and `protocol-registry.schema.json` — frozen first-stage inventory plus compatibility-preserving registered protocol extensions; the composition core is registered without rewriting Day49 historical counts.
- `reference/multi_resource_bundle.py` — serializable SQLite all-or-nothing bundle ledger.
- `reference/distributed_bundle_commit.py` — linearized persistent decision-log reference for DB-C2PC.
- `reference/replicated_decision_log.py` — three-independent-SQLite quorum and stale-epoch reference model.
- `recovery/` — process-crash, restart, lost-ACK and conflicting-replay fault injection.

Run:

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\composition-core\conformance\Test-CompositionCore.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\reference\Test-ProfileLifecycle.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\reference\Test-OfferWindow.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\formal\Test-ProfileLifecycleFormal.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\formal-combined\Test-CombinedFormal.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\conformance\Test-InterfaceConformance.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\recovery\Test-CrashRecovery.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day24\Test-ConcurrentResourceStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\security\Test-SecurityBenchmark.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day26\Test-SecureBoundStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day28\Test-DistributedCommitStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day29\Test-ReplicatedDecisionLog.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day30\Test-MultiprocessFaultStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\formal-distributed\Test-DistributedFormal.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day32\Test-RefinementStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day33\Test-AcceptReceiptStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day34\Test-ReceiptEncodingStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day35\Test-ProofBoundaryGrid.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day36\Test-ProofTimingStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day37\Test-FragmentNetworkStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day38\Test-TransportMechanismStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day39\Test-MultiMechanismExecution.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day40\Test-FeedbackAwareSelection.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day41\Test-SelectionReservationStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day42\Test-NegotiationTimelineStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day43\Test-AgentRpcRecoveryStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day44\Test-MultiResourceCommitStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day45\Test-ReplicatedResourceStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day46\Test-ReplicatedResourceTimingStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day47\Test-ReplicatedResourceEventStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day48\Test-TimingAblationStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day49\Test-ProtocolRegistry.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day50\Test-CrossRuntimeInterop.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day51\Test-HttpFaultInterop.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day52\Test-LogicalLossStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day53\Test-UdpDatagramStudy.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day54\Test-TimerSemanticsDecision.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day55\Test-AbsoluteScheduler.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day56\Test-TimerFormal.ps1'
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day57\Test-EnvironmentReadiness.ps1'
# Run only after the preceding gate reports READY_FOR_KERNEL_BASELINE:
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day57\Invoke-KernelBaseline.ps1' -Run
```

This directory is a research draft. It does not replace the canonical V0.3 package yet.
