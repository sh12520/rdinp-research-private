# RDINP V3-B0 timing qualification report contract (draft)

Status: non-binding design draft. This contract addresses the provenance gap between a numeric D/Rmax profile, the evidence used to justify it, and a preregistered qualification claim. No host report or qualified profile is produced by this document. Do not change the current production schemas or relabel the synthetic profile on its basis.

## 1. Two claim bases; do not conflate them

### Statistical operating-domain claim

The report may support only a bounded statement about a named host/network operating domain, for example: “at least `p` of independently sampled run blocks satisfy the jointly registered D/Rmax and protocol-completion criteria with family-wise confidence `c`.” It is not a deterministic upper bound for all future runs. The protocol's conditional A=9 theorem still separately requires, for each claim unit, `8D + Rmax < RTO`.

Before collection, freeze `p`, `c`, multiplicity `M`, claim units, one- or two-sided treatment, independent unit, fixed sample count, runtime domain, fault profile, data-retention rules, and all violation rules. Use `M=12` for one joint D/Rmax claim per current request/response family, or `M=24` if dispatch and successful-response bounds are tested as separate claims; each additional operation stratum or separately claimed runtime domain increases M. The exact current operation inventory is in `rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json`.

Use a fresh run block/session as the sampling unit, not individual packets, retries, or observations nested within one process. A block's pass/fail rule must be frozen before collection and must include all required observations for the claim unit. Missing, malformed, unjoinable, or incomplete evidence is not silently dropped; it is a failure or an explicitly preregistered non-qualification outcome. Keep every failed block in the denominator. The current candidate plan gives zero-violation sample-size examples only; when violations occur, report a preregistered exact one-sided binomial bound and all failures, not only the observed maximum.

### Conditional external hard-bound claim

A statistical sample maximum cannot qualify `D` or `Rmax` as a hard bound. A conditional hard-bound report must bind exact, independently reviewable external guarantees for every claimed D/Rmax component, the hardware/software/network scope to which each guarantee applies, assumptions, enforcement/monitoring method, and explicit invalidation conditions. The derived protocol conclusion remains conditional on those guarantees and the frozen loss/RTO assumptions. A document hash alone is not proof that its guarantee applies.

## 2. Acyclic provenance and identity binding

Use a directed, acyclic identity chain; never place a report hash inside the evidence manifest that the report itself hashes.

1. The preregistration binds protocol/version, the exact operation inventory, profile hash, runtime-domain strata, sampling unit, targets, multiplicity, fixed N, fault scenarios, deadline rules, exclusions, and failure handling.
2. The timing profile freezes per-operation `RTO`, `D`, `Rmax`, and exact derived arithmetic. It does not contain a future qualification-report hash.
3. Every endpoint event record binds the preregistration and timing-profile hashes, run/block identity, operation key, message-attempt identity, and that host's own monotonic timestamps. Client and server monotonic timestamps are never subtracted from each other.
4. A canonical evidence manifest lists each raw event ledger, capture, environment record, and verifier input by relative path, byte count, role, and SHA-256; its own canonical hash is fixed before report generation.
5. The report binds the preregistration, profile, operation inventory, evidence manifest, verifier source/build, and (for a statistical claim) the fixed analysis method. The report may be hashed or signed afterward for distribution, but that final hash is not fed back into steps 1–5.

The client/server ledgers must also agree on run/block/operation identities and on the profile and plan digests. A mismatch, missing side, broken event chain, capture identity mismatch, or post hoc plan/profile mutation prevents qualification.

## 3. Minimum report fields

The eventual closed-object report schema should require:

- immutable report ID, protocol version, claim basis, report status, and evidence class (`SYNTHETIC_FIXTURE`, host-observation evidence, or external-guarantee evidence);
- hashes for preregistration, profile, operation inventory, raw evidence manifest, verifier source/build, and relevant schema versions;
- exact client/server runtime-domain fingerprints (hardware class, OS/kernel/build, runtime, clock source/resolution, scheduler/power policy, interface/path, load/fault profile, and collection interval);
- one claim record for each `(operationClass, runtimeStratum, claimMetric)` with exact `RTO`, `D`, `Rmax`, strict A=9 margin, planned/observed independent-block counts, violation counts, and the registered statistical bound or external-guarantee reference;
- the exact family-wise method, `p`, `c`, `M`, fixed N, per-claim interval, all failures, and the rule used for incomplete blocks;
- verifier-produced checks for identity/hash consistency, operation inventory completeness, timing arithmetic, event joins, sample accounting, and status eligibility.

Do not accept `profileClass=OBSERVED_HOST_PROFILE` or `qualificationStatus=CONDITIONAL_OBSERVED_ENVELOPE` as evidence by themselves. A label is descriptive only; any deployment plan must bind both the unchanged profile hash and the separately verified report hash. Synthetic fixtures can validate the schema and verifier but must never emit a host-qualified status.

## 4. D/Rmax measurement semantics that still need preregistration

- `D_i` is reconstructed on one sending host from successive `sendto`-success-return monotonic timestamps and the prior RTO: `sendtoReturn_i - (sendtoReturn_(i-1) + RTO)`. Freeze how scheduler overshoot, sendto call time, negative values, and a missing retry are classified.
- `R_i` is measured from the matched attempt's local `sendto` return to that same host accepting the semantically valid matching response. A response at or after either the per-attempt or operation deadline is late and cannot count as success.
- Planned request/response loss must be distinguishable from a delivered but slow/invalid response through joined endpoint/capture evidence. Freeze which observations count as a successful round trip for Rmax and how unobservable loss is treated; do not infer a zero-latency response from a missing record.
- D measurement requires retry transitions. A no-retry block has no D observation, not `D=0`; freeze a per-claim `minimumRetryTransitions`, how the transitions are induced, and whether normal-load and forced-timeout are separate claim families. For a claim about the worst legal A=9 dispatch path, assess requiring 8 retry transitions in each independent block. A candidate block schema/verifier now represents this value and keeps insufficient-transition blocks in the failure denominator, but it does not establish the registration's authenticity or parse the raw ledger content.
- Freeze whether MID, PRE_EXPIRY and POST_EXPIRY share one operating stratum. If their code paths or load conditions are separate claims, increase M before collection.

## 5. Current scope and gate

The operation-inventory correction is local and reproducible; its status is `INVENTORY_ONLY_NOT_QUALIFICATION`. A closed Draft 2020-12 report-envelope candidate schema exists at `rdinp-v3b0-timing-qualification-report-candidate.schema.json`. The latest v10 synthetic checker passes 16/16 schema/fixture cases in `rdinp-v3b0-clock-qualification-v3-timing-report-schema-check-v10-20260924.json`; it recomputes exact family-adjusted one-sided Clopper–Pearson upper bounds for its synthetic records and rejects a changed bound/confidence without recomputation. This is explicitly a fixture-only calculation: `hostEvidenceQualified=false`, `hostDataIntervalsRecomputed=false`. The raw evidence-manifest schema/verifier synthetic suite v5 reports 15 tests, 0 failures/errors, 1 platform-limited symlink skip, and no host evidence resolution. Statistical arithmetic v5 passes 12/12 synthetic/reference cases. A revised one-block D/Rmax evidence schema v2 and verifier measure successful latency through semantic acceptance; its v4 synthetic suite has 14 tests. Event Schema v2 shape tests pass 10/10, strict JSONL parser tests 11/11, the profile-aware one-endpoint reducer tests 12/12, the exact endpoint identity/content join v4 tests 12/12, and the manifest-bound raw-ledger-to-block builder v2 tests 6/6. The builder derives one block from source ledger bytes, binds them through the evidence manifest, and recomputes the block arithmetic; it still does not resolve the registered claim from the preregistration. A plan-key reconciliation candidate was then added; its v2 synthetic suite passes 15/15 and preserves missing, duplicate, unexpected, incomplete, and claim-binding gaps, but it does not calculate statistical bounds or qualify hosts. These synthetic tools do not establish real timestamp sampling placement, network loss attribution, PCAP/relay joins, statistical independence, or host qualification. The statistical target, confidence, independent block definition, retry-coverage rule, final runtime strata, and hard-bound evidence route remain unselected. No evidence in this draft changes `SYNTHETIC_ONLY`, qualifies Linux or Windows, or authorizes a remote run. Next local work is to freeze a machine-readable claim/key table and bind it to the preregistration, integrate actual evaluation outputs, then add PCAP/relay joins and independent implementation/sampling-bound review before any host package is prepared.
