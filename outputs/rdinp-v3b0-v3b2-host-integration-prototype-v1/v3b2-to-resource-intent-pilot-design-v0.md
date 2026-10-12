# V3-B2 to RDINP V0.4 resource-intent reconciliation — note v0

Status: reconciliation/checklist only. The workspace already contains a substantially more developed RDINP V0.4 resource-negotiation candidate. The generic message skeleton below is illustrative, is **not adopted**, and must not be implemented as a second competing protocol. Use this note to identify which V0.4 semantics and evidence still need to be linked to the separate V3-B2 clock-transfer engineering sub-study.

## 1. Reconciliation question and evidence gap

The V3-B2 branch has a local software prototype for bounded, duplicate-aware transfer finalization, but it is not the resource-negotiation branch. The parent workspace separately contains the much more developed V0.4 resource-negotiation candidate. Therefore the V3-B2 result must not be used to claim a missing resource mechanism, and the clock certificate must not simply be replaced with a second, incompatible resource message family.

**Candidate reconciliation question.** Which, if any, claim-bearing V0.4 signed offer/decision/proof exchanges remain unsupported when assessed against the concrete V3-B2 findings about bounded payloads, chunked proof transfer, duplicate/idempotency semantics, fragmentation-aware capture, and deadline evidence? The answer must be established by comparing exact versioned schemas, implementations, tests, and experiment manifests—not by analogy between protocol names.

Measure the crosswalk by message-size bounds, actual transport binding, proof-authentication coverage, idempotency identity, deadline-assumption equality, evidence joins, and explicit claim boundaries. If V0.4 already closes a property, record that and do not add another implementation. Any proposed gap must name the exact uncovered message/state transition and the existing tests/evidence that fail to cover it.

**Gap classification.** No new literature or protocol novelty gap is established by this local code review. The immediate task is an implementation/evidence reconciliation. A literature-gap or novelty claim still requires a current, cited comparison before use in the thesis.

## 1.1 Reconciliation with the existing RDINP V0.4 candidate

The parent workspace's `outputs/6g-rdinp-v0.4-draft/README.md` already lists signed intent offers, signed resource-bundle requests, deterministic OFFER windows, atomic multi-resource bundles, PREPARE votes, decision certificates, persistent recovery, and security-inclusive JWS/COSE studies. Therefore this note does not establish a missing resource-negotiation protocol. The high-value next step is to connect evidence and claims across the existing V0.4 candidate and the separate V3-B2 host-transport branch.

| Concern | Existing V0.4 artifacts and concrete checks | Relation to V3-B2 branch | Reconciliation task; do not duplicate |
|---|---|---|---|
| Intent offer and deadline | `negotiation-offer.schema.json`, `negotiation-offer-receipt.schema.json`; `reference/test_offer_window.py::test_valid_offer_returns_machine_readable_receipt`, `::test_window_must_leave_terminal_path`; `reference/test_profile_lifecycle.py::test_default_offer_window_is_derived_from_both_directional_bounds` | V3-B2 transports a clock-certificate finalization object, not an intent offer | Map exact offer digest/deadline/receipt semantics to the transport claim boundary |
| Resource bundle and snapshot | `resource-bundle-request.schema.json`, `resource-bundle.schema.json`, `resource-bundle-receipt.schema.json`; `reference/test_multi_resource_bundle.py::test_one_infeasible_dimension_rolls_back_every_dimension`, `::test_stale_resource_version_is_rejected`, `::test_concurrent_bundles_cannot_oversell_or_partially_reserve`; Day-24 `test_full_rdinp_never_exceeds_declared_lower_bound` | V3-B2 has no resource vector or capacity admission | Reuse V0.4's resource object; do not introduce the illustrative fields below as a second API |
| Multi-agent decision | `prepare-vote.schema.json`, `decision-certificate.schema.json`, multi-resource terminal evidence; `reference/test_distributed_bundle_commit.py::test_all_prepared_produces_one_commit_certificate`, `::test_concurrent_coordinator_and_recovery_choose_one_durable_decision`; Day-44 `test_D44_R03_atomic_decision_resource_correspondence`, `test_D44_R04_no_capacity_or_binding_violation` | V3-B2 is a two-host clock-transfer transaction and does not prove atomic resource commit | Compare terminal/evidence joins and identify which large proof objects need bounded transport |
| Persistent recovery and replicas | V0.4 recovery, replicated decision-log, and distributed formal artifacts; `reference/test_distributed_bundle_commit.py::test_durable_commit_is_replayed_after_coordinator_crash`; Day-44 `test_D44_R05_predecision_crashes_abort`, `test_D44_R06_postdecision_crashes_replay_commit` | V3-B2 candidate state is process-local and explicitly lacks same-attempt restart recovery | Keep recovery claims with V0.4; do not infer them from the V3-B2 transfer ledger |
| Authentication and wire budget | V0.4 `security/` and Day-25/26 security-inclusive studies listed in its README; Day-50 `test_D50_R03_signature_scope_and_tamper_controls`, `test_D50_R06_client_verification_gate` | V3-B2's auth-envelope tables are hypothetical byte placeholders with crypto CPU excluded | Recompute with the actual V0.4 JWS/COSE encodings and target fields before transferring any size/deadline conclusion |
| Bounded timing model | V0.4 Day-46/47 replicated-resource timing and primitive-event studies; Day-46 `test_D46_R02_formula_recomputed_for_every_contract`, `test_D46_R04_deadline_minus_one_rejects_before_prepare`; Day-47 `test_D47_R10_formula_terms_have_event_coverage_without_wall_clock` | V3-B2 has a separate conditional 187-chunk GET model, not a resource-negotiation timing proof | Compare assumption sets and evidence coverage, not only headline deadlines |
| Composition-core freeze and clock gate | `composition-core/FREEZE-RECORD.md` says core candidate frozen/root-registry integrated but cross-host validation pending; `CLOCK-GATE-REPORT.md` says interval arithmetic/probe implementation pass, two-host qualification pending | V3-B2 finalizes a V3-B0 clock candidate but does not implement the V0.4 `BOUNDED_OFFSET_INTERVAL` certificate contract | Treat V3-B2 as a possible transport implementation study only; first prove field/state/evidence compatibility with the V0.4 clock-sync schema |
| Clock certificate contract | `composition-core/clock-sync/bounded-clock-certificate.schema.json`, `clock_bound.py`, and `CROSS-HOST-EXPERIMENT-PLAN.md` specify four timestamps per sample, interval intersection, drift allowance, validity and Profile offset rejection | V3-B2 transfer carries a 25-sample V3-B0 transcript and a candidate certificate in 351-byte chunks under its own schema | Do not reuse its 25-sample vector, hash, or deadline values as V0.4 clock evidence; map exact certificate semantics and required raw evidence first |
| Cross-host clock qualification | V0.4 plan requires two independent hosts, preregistered delay/timestamp/drift bounds, raw four-timestamp capture, equality/within/plus-one cases, and a pre-resource-mutation rejection | The V3-B2 branch has failed/incomplete host attempts and a local clone smoke only | A V3-B2 PASS is not a V0.4 clock-gate PASS; a new, version-correct two-host run remains a separately authorized gate |
| Packet/capture qualification | V0.4 Day-53 UDP semantics and Day-57–60 evidence; separate V3-B2 fragment-filter failure | The experiments use distinct versions, topologies, and claim boundaries | Preserve separate manifests and only join evidence through an explicit versioned crosswalk |

The names `INTENT_PROPOSE`, `RESOURCE_OFFER`, `RESERVE`, `COMMIT`, `ABORT`, and `STATUS_QUERY` in this note are conceptual labels only. They must not be treated as additions to the V0.4 message registry. Before implementation, build a read-only crosswalk from actual V0.4 schema/state-machine fields and identify a specific evidence gap that V0.4 does not already close.

### Local crosswalk verification performed

On 2026-09-24, the following existing V0.4 unit suites were run from the workstation with the local Python 3.13 environment and `PYTHONDONTWRITEBYTECODE=1`:

| Existing test suite | Result | Main coverage represented |
|---|---:|---|
| `reference/test_profile_lifecycle.py`, `test_offer_window.py`, `test_multi_resource_bundle.py`, `test_distributed_bundle_commit.py` | 47/47 passed | Pinned profiles/deadlines, derived offer window, atomic multi-dimension reservation, stale-version rejection, idempotent reserve, durable commit/recovery, tamper rejection |
| `experiments/day24/test_concurrent_resource_simulator.py` | 7/7 passed | Capacity lower bound, constructed over-selling baseline, resource-change/pending-state ablations |
| `experiments/day44/test_resource_commit_study.py` | 10/10 passed | 120-row two-resource commit/crash matrix and atomic decision/resource correspondence |
| `experiments/day46/test_replicated_resource_timing.py` | 10/10 passed | Recomputed deadline contracts, equality boundary, no-quorum/ B+1/fragment fail-closed cases |
| `experiments/day47/test_replicated_resource_event_study.py` | 10/10 passed | Primitive-event coverage of formula terms, recovery boundaries, and B+1 classification |
| `experiments/day50/test_cross_runtime_interop.py` | 8/8 passed | 432 timing responses, signature scope/tamper controls, resource side effects/replays, independent client verification |
| `composition-core/clock-sync/test_clock_bound.py` | 5/5 passed | Local four-timestamp interval arithmetic and negative certificate cases; no socket or cross-host run |
| **Total selected reconciliation suites** | **97/97 passed** | Existing V0.4 software/evidence checks only |

Separately, the V0.4 `CLOCK-GATE-REPORT.md` records 2/2 clock-certificate examples passing JSON Schema validation; those example checks are not included in the 97 unit-test count.

This is a fresh local rerun of selected unit suites, not a rerun of any V0.4 experiment matrix, not target Linux/Windows cross-host execution, and not proof that all V0.4 gates pass today. The evidence confirms that a second generic resource-reservation state machine would duplicate substantial existing work. A remaining plausible seam is integration/reconciliation between the V3-B2 bounded certificate-transfer engineering and V0.4's actual signed decision/proof transport, but it is **not yet established as a gap**; inspect those exact interfaces and size/deadline artifacts before proposing code.

### Clock-gate implementation boundary found by static inspection

This is a code-reading risk note, not a demonstrated exploit and not a rejection of the interval arithmetic. The V0.4 cross-host clock gate must say whether its evidence is trusted only in a controlled test environment or is intended to be cryptographically bound to the negotiating agents.

| Observation in current V0.4 clock artifacts | Evidence | Consequence to resolve before a security claim |
|---|---|---|
| The bounded-clock certificate Schema requires identities, timing assumptions, four-timestamp samples, interval intersection, drift allowance and validity, but has no signature/authentication field. | `../6g-rdinp-v0.4-draft/composition-core/clock-sync/bounded-clock-certificate.schema.json` (required/properties); the V0.4 security report's signed-vector scope is four composition messages plus three terminal records. | Arithmetic correctness does not authenticate who supplied the timestamps or who computed the certificate. Decide whether the experiment assumes trusted endpoints/out-of-band integrity or add a separately versioned signed evidence binding. |
| The composition Profile pins clock model and numeric bounds, while the four signed composition-message schemas bind a Profile reference but do not expose a clock-certificate ID/digest field. | `../6g-rdinp-v0.4-draft/composition-core/rdinp-composition-profile.schema.json`; `rdinp-composition-message.schema.json`; normative core §3 says a fresh certificate is required. | The signed intent/commit objects visibly bind the Profile, but this code review found no explicit field proving both endpoints used the same certificate instance. Confirm whether an external evidence binding is intended; otherwise add and test one before claiming certificate-to-negotiation binding. |
| The UDP clock client discards the source tuple returned by `recvfrom` and checks `probeId`/`sequence` but not the response `type`. | `../6g-rdinp-v0.4-draft/composition-core/clock-sync/clock_probe_client.py` around lines 48–52. | A matching identifier is correlation, not source authentication. At minimum a controlled-run profile must pin the expected peer and check the message type; hostile-network authentication needs more. |
| Probe datagrams are not fully shape/type-checked at either endpoint; the client coerces timestamp values with `int(...)`, and its per-sample exception list does not include all malformed-JSON-value cases. The server accepts any parseable object with the request type and does not validate the expected peer, probe ID format, or sequence range. | `clock_probe_client.py` lines 48–60; `clock_probe_server.py` lines 31–47; `test_clock_bound.py` contains five arithmetic/negative-vector tests but no socket/parser adversarial tests. | This does not invalidate the pure interval formula, but it means malformed or injected packets are not covered by the current probe evidence. A new version should use closed request/response validation, exact type and integer checks, explicit peer policy, and negative datagram tests before relying on these probes outside a tightly controlled path. |
| The UDP probe response is unsigned, and the server responds to any minimally parseable `CLOCK_PROBE_REQUEST` with echoed identity fields. | `../6g-rdinp-v0.4-draft/composition-core/clock-sync/clock_probe_server.py` around lines 32–46. | Probe samples are not cryptographically attributed to the responder. Keep this utility within its declared test boundary or add a signed response contract. |
| Timestamp error `E` and relative drift are command-line contract inputs; the probe uses `int(time.time() * 1e9)` at both ends. | `clock_probe_client.py` arguments and `realtime_ns()`; `clock_probe_server.py::realtime_ns`; `CROSS-HOST-EXPERIMENT-PLAN.md` requires preregistration of `D`, `E`, and drift. | The interval is only as sound as those externally justified bounds. Record clock source, synchronization status and timestamp API characterization; do not treat nanosecond units as nanosecond accuracy. |
| The server waits in blocking `recvfrom` until its exact request count is met; no inactivity/overall deadline is present. A test-only clock-offset injection flag is on the same CLI. | `clock_probe_server.py` receive loop and `--clock-offset-ns` argument. | The host runbook needs a bounded process watchdog and must explicitly force the production offset to zero. A client failure can otherwise leave the server waiting. |

These points are within the frozen-package review boundary. This reconciliation note is stored in the separate V3-B2 prototype directory; it does not alter the V0.4 schemas, source, manifests, examples, or experiment evidence. The 5/5 clock-bound unit result covers interval math only, not these trust, binding, timestamp-quality, or process-termination questions.

### Cross-host gate executability and freshness audit

This is a readiness audit of the existing artifacts, not authorization to launch a host run. Static inspection on 2026-09-24 found the following additional items to resolve before treating the V0.4 clock gate as executable end to end:

| Item | Current evidence | Status and next decision |
|---|---|---|
| Cross-host orchestration and evidence join | `clock-sync/` contains the client, server, arithmetic helper, schema, arithmetic tests, and non-qualifying loopback smoke; no cross-host run-once/orchestration script, composition-core adapter, or validator that joins the resulting certificate to resource-trial evidence was found in that directory or by searching the V0.4 composition-core/experiments tree for `clock_probe`. | The experiment plan is a procedure, not a ready-to-run integrated gate. Specify the orchestration, watchdog/cleanup, trial IDs, raw-evidence schema, and validator before launch; do not improvise these during a formal run. |
| Certificate age/freshness enforcement | The Profile schema has `clockCertificateMaxAgeMs`; the certificate schema carries `validForNs` and samples, but no explicit issuance/creation/expiry field. The clock helper computes drift through `validForNs`, while the only located conformance assertion involving `clockCertificateMaxAgeMs` checks that it is zero for `SHARED_MONOTONIC_DOMAIN`. | A duration is not itself an age anchor. Define which local event starts certificate validity, how both peers learn/check freshness without comparing unrelated monotonic epochs, and how `validForNs` relates to Profile max age. This is an apparent unclosed semantics/implementation seam, pending normative-owner review. |
| Certificate-instance binding | Search of the V0.4 composition-core and experiment sources found no `clockCertificateId`/digest in the Profile or signed composition messages and no adapter consuming `certificateId`. | Decide whether the certificate is only qualification evidence or a runtime prerequisite bound to each negotiation. If it is the latter, specify a versioned binding and negative tests; do not treat certificate availability on one endpoint as proof that both endpoints used the same instance. |
| Repository status wording | `composition-core/README.md` says the core does not replace the broader registry until registry integration and cross-host validation are complete. `FREEZE-RECORD.md` says root-registry integration is completed and cross-host validation remains pending. | This is stale/underspecified status prose, not contradictory experiment evidence. Correct the README in a future reviewed documentation revision; do not modify the frozen package as part of this side-branch. |

The absence statements above are limited to the searched V0.4 composition-core and experiment paths as of the audit date. They do not prove that an external deployment wrapper or out-of-band trust binding does not exist. Until those owners confirm the intended boundary, classify the overall V0.4 `BOUNDED_OFFSET` gate as **not yet end-to-end host-run-ready**, even though the interval arithmetic and local probe implementation have passing evidence.

### Required decisions before authorizing a host run

These are scope/semantics choices, not implementation defaults. A host run should remain blocked until the protocol owner records the answers in a versioned addendum:

1. **What is being qualified?** A clock-estimator experiment only, or runtime admission to resource negotiation. The former can end at a validated certificate; the latter must show how both peers bind and enforce the same fresh certificate before any resource side effect.
2. **What is the trust boundary?** A controlled lab with trusted endpoints and preserved raw traces, or an adversarial network requiring authenticated probe messages and authenticated certificate/evidence binding. The unsigned current UDP probes support only the former boundary unless separately upgraded.
3. **What starts certificate validity and how is age checked?** Define the validity anchor, the relation between `validForNs` and Profile `clockCertificateMaxAgeMs`, and a rule each peer can enforce without comparing unrelated monotonic-clock epochs.
4. **What is the host-run scope?** The current plan combines raw clock probing with equality/within/plus-one cases and resource-commit/recovery scenarios. State whether the first run is clock-only or integrated composition; for the latter, identify the exact runner, trial IDs, side-effect oracle, capture oracle, and result validator.
5. **What justifies `D`, `E`, and drift?** Freeze sample count/spacing/validity and cite the clock source, synchronization service/status, timestamp characterization, and conservative bounds. A value expressed in nanoseconds is not evidence of nanosecond accuracy.
6. **What is the stop rule?** Define endpoint watchdogs, partial-evidence preservation, safe cleanup, plus-one no-side-effect oracle, and what invalidates rather than retries the run.

If the owner chooses clock-only qualification, the resource-intent hypotheses H1–H6 remain outside that run. If the owner chooses runtime clock gating, a versioned certificate-to-negotiation binding and end-to-end validator are prerequisites; do not retrofit them into the frozen V0.4 package or infer them from V3-B2.

## 2. Illustrative minimal scope, conditional on finding a real gap

The following scope is a fallback template only. Do not start a new implementation from it unless the read-only V0.4 crosswalk identifies a concrete uncovered property and a reviewer confirms that the existing V0.4 reference model, conformance suite, and experiments do not already test it.

### In scope for the first model

- Two logical roles: one requester and one provider. The provider owns the authoritative capacity ledger.
- A small, unit-typed resource vector, initially `computeMilliCore` and `bandwidthKbitPerSecond`; each request also carries minimum service constraints and a bounded lease duration.
- A provider capacity snapshot with monotonically increasing local `capacityVersion`.
- A two-stage progression: first bilateral feasibility and state agreement; then two requesters contending concurrently for the same provider to test atomic capacity conservation.
- Fixed participant identities, fixed endpoints, and a preregistered loss/delay/processing envelope. Dynamic discovery, mobility, key discovery, and cross-provider federation are excluded.
- Relative durations and each endpoint's own monotonic clock. No monotonic timestamp is compared across hosts.

### Out of scope

This pilot does not claim 6G bearer guarantees, arbitrary-loss liveness, fairness across an unbounded population, production security, crash recovery, or mobile-agent discovery. It does not transplant the clock experiment's `B=2`, three-copy policy, payload cap, or deadline values without a new resource-protocol analysis.

## 3. Candidate message/state skeleton

Names and fields below are design prompts, not frozen enums or schemas. Every message should be a closed versioned object with a canonical-size check before send and before parse.

| Message | Minimum semantic fields | Provider/requester effect |
|---|---|---|
| `INTENT_PROPOSE` | negotiation ID, requester/provider IDs, requested resource vector, service constraints, policy ID, relative deadline budget, idempotency key | Provider validates syntax and computes an offer or rejection; no capacity is consumed yet |
| `RESOURCE_OFFER` / `RESOURCE_REJECT` | negotiation ID, exact offered vector or reason, observed capacity version, offer digest, proposed lease duration | Requester evaluates the exact offer; no implicit acceptance |
| `RESERVE` | negotiation ID, offer digest, expected capacity version, requested hold duration | Provider atomically rechecks capacity and version; if feasible, creates one tentative reservation |
| `RESERVE_ACK` / `RESERVE_REJECT` | reservation ID, exact vector, offer digest, provider capacity version, remaining hold budget or typed reason | Both sides bind the tentative reservation; stale version or insufficient capacity is explicit rejection |
| `COMMIT` | negotiation ID, reservation ID, offer digest, commit idempotency key | Provider atomically changes the reservation to committed at most once |
| `COMMIT_ACK` | negotiation ID, reservation ID, agreement digest, terminal status | Requester accepts success only for the exact matching agreement |
| `ABORT` / `RELEASE` | negotiation ID, reservation ID if known, reason, idempotency key | Provider aborts a tentative hold or releases a committed allocation only under the specified policy |
| `STATUS_QUERY` / `STATUS` | negotiation ID, operation/offer digest, known reservation ID | Resolves an uncertain response without creating a second logical operation |

Minimum provider states to model: `ABSENT`, `OFFERED`, `RESERVED`, `COMMITTED`, `REJECTED`, `ABORTED`, `EXPIRED`, and observed `UNKNOWN`. `UNKNOWN` is an observation, not a successful terminal result. Conflicting replays never overwrite an existing binding. Exact duplicate operations are idempotent; a same-key/different-payload operation is rejected.

**Resource invariant.** For each capacity dimension `j` at provider-local instant `t`:

`sum(committed[i][j] for active i) + sum(reserved[i][j] for live reservations) <= capacity[j, capacityVersion(t)]`.

Admission and reservation creation must be one atomic ledger transition. The provider rechecks the capacity version and all dimensions at `RESERVE`; a stale offer cannot silently reserve the old snapshot. What happens if capacity falls after commit is intentionally a separate revocation-policy decision, not hidden inside this pilot.

## 4. Determinism, deadlines, and uncertainty

The protocol should state conditional guarantees in terms of explicit parameters, not “reliable UDP”:

- maximum consecutive dropped copies `B` per registered direction/flow;
- copies per logical operation and whether they are contiguous in the exact loss-accounting stream;
- maximum one-way delivery delay `Delta`;
- endpoint validation, queue, ledger-transition, and response-generation bounds;
- a local absolute negotiation deadline and provider-local reservation lease;
- bounded operation count, message size, concurrent reservations, and replay/collector storage.

If the design keeps the three-contiguous-copy/B=2 mechanism, the finite-loss lemma guarantees at least one delivered copy only when the measured stream satisfies that exact bound. It does not by itself prove a deadline: serialization, propagation, queueing, and endpoint work must also fit. Every retry is the same logical operation ID with a physical-copy discriminator; a retry must not obtain a fresh deadline or consume another reservation.

For a `COMMIT` whose acknowledgement is missing, the requester must query the same negotiation/reservation identity within the remaining deadline. It may not infer rejection from silence. If the bounded channel model and remaining time do not permit a conclusive `COMMITTED` or non-commit terminal receipt, report `UNCONFIRMED` and invalidate the trial. Do not count an unconfirmed local result as a globally agreed rejection. A separate proof must show that the provider's lease cannot remain silently allocated beyond its local expiry under the declared failure model.

The lease protocol must avoid comparing host monotonic epochs. One candidate is for the provider to start a local lease on `RESERVE` receipt and return a conservative remaining-duration budget. The requester needs a guard that accounts for bounded request/ack delay, provider work, and the next commit transit. Derive and test this guard before selecting numeric lease values; do not use wall-clock synchronization as an implicit substitute.

## 5. Crosswalk checklist (not a new protocol hypothesis set)

The H1–H6 labels below are audit categories retained from the fallback pilot framing. First locate the corresponding V0.4 property, source transition, existing test, and experiment evidence. Re-testing a property in a second state machine is not progress unless a documented mismatch or uncovered boundary is found.

| Hypothesis | Required evidence |
|---|---|
| H1 — conservation | Exhaustive/model-checked traces never exceed any provider capacity dimension, including simultaneous competing requests and capacity-version changes before reserve |
| H2 — agreement | Any `COMMITTED` requester receipt and provider terminal record carry the same negotiation ID, exact vector, policy version, capacity version, and agreement digest |
| H3 — idempotency | Duplicates/reordering never create a second reservation or commit; conflicting identity/payload reuse is rejected without changing prior state |
| H4 — bounded completion | Under every enumerated trace satisfying the frozen loss/delay/processing assumptions, a feasible request commits or a rejection/abort is evidenced by the deadline |
| H5 — bounded resources | Peak provider reservation ledger, digest cache, requester collectors, message bytes, and lease occupancy stay within preregistered caps |
| H6 — fail-closed boundary | Assumption breach, missing terminal evidence, process restart, stale offer, or deadline exhaustion cannot be reported as successful agreement; no unconfirmed result is mislabeled as rejection |

Model checking and deterministic simulation should precede any socket test. The first finite model should include: stable capacity; capacity reduction between OFFER and RESERVE; capacity change after RESERVE but before COMMIT; two concurrent requesters competing for the final unit; duplicate and reordered copies; B-boundary loss and B+1 breach; lost COMMIT_ACK followed by STATUS; lease expiry; and process restart. For traces outside the declared channel envelope, assert fail-closed classification, not impossible global agreement.

## 6. Method and staged execution plan

1. **Read-only field/state crosswalk:** enumerate actual V0.4 schemas, state transitions, invariants, relevant conformance tests, and experiment gates. Link each claim to a source file and test; do not create another message registry.
2. **Gap decision:** for each of H1–H6 above, classify it as already covered, partially covered, or absent in V0.4. A gap is “absent” only if neither implementation tests nor experiment evidence covers the property.
3. **Reproduce the closest existing check:** run or inspect the narrowest existing V0.4 test before proposing any new test. If the current result already closes the question, record that and stop this side-branch.
4. **Conditional extension only:** if a specific transport/evidence gap remains, design the smallest differential test in the V0.4 package's own schema and terminology. Do not transplant the v3b2 clock schema, message names, authentication placeholders, or unverified deadline assumptions.
5. **Only then consider host qualification:** a new package, hashes, evidence contract, capture/PMTU design, safety review, and explicit human authorization are prerequisites. The current V3-B2 clock package is not that authorization.

## 7. Baselines, metrics, and decision rule

Only if the crosswalk finds a genuine uncovered resource-admission property, compare at least:

- naive `PROPOSE → ACCEPT` with no tentative resource reservation (expected to expose a concurrent overbooking counterexample);
- idempotent reserve/commit with no capacity-version recheck (expected to expose stale-offer misadmission);
- the full candidate with atomic reservation, version recheck, deadline-bound retries, and explicit terminal evidence.

Report safety-violation count, deadline completion/`UNCONFIRMED` count, terminal agreement rate, stale-offer rejection correctness, duplicate-created reservation count, max live reserved vector, reservation leakage duration, message/byte/operation counts, and model state-space size. Do not optimize only average latency: the scientific target is the worst legal trace inside the declared finite model.

**Stop/advance rule:** first stop if V0.4 already covers the proposed property. Otherwise, advance from analysis to an extension only after an exact uncovered invariant/evidence row is documented. If a property fails, preserve the counterexample and revise a new design version; do not weaken the oracle after seeing results.

## 8. Risks and open decisions

1. The channel model may be too strong or not representative of a wireless path; it needs separate empirical validation and must remain a conditional premise.
2. Admission fairness and tie-breaking with two requesters are not yet specified. The initial model should decide whether provider serialization is sufficient or whether a deterministic decision window is part of the mechanism.
3. A committed allocation can outlive client uncertainty; lease expiry, release authority, and provider restart recovery need a precise invariant.
4. Authentication fields can change datagram size, chunk counts, deadline, and collector budgets; the adjacent V3-B2 security calculations show this coupling but do not select an authentication scheme.
5. Literature novelty is unverified. Before proposal-level claims, compare against distributed reservation, admission control, lease-based coordination, transaction/2PC, and bounded-retry protocols with current primary sources.

## 9. Immediate next deliverable

The read-only crosswalk and clock-gate static audit are now recorded in §§1.1–1.2, with 97 selected V0.4 local tests passing and the separate 2/2 certificate-example schema check noted above. No uncovered resource-admission property has been established; do not start the fallback H1–H6 protocol model.

The next decision is an owner/reviewer decision about the V0.4 bounded-clock trust boundary, certificate freshness anchor, and whether certificate identity must be bound to each negotiation. Once those semantics are settled, the V0.4 owner can determine whether to version an integration change and build a dedicated cross-host harness. Until then, keep the frozen V0.4 package untouched and do not launch a host qualification. The V3-B2 clock-transfer prototype remains a separate engineering sub-study, not a substitute gate.
