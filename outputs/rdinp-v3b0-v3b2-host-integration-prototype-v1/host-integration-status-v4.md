# V3-B0 / v3b2 host-integration status v4

Date: 2026-09-24

Status: local design/prototype work only. Nothing in this revision is frozen, deployed, host-qualified, or authorized for a formal run.

## Current stage

The V2 attempt-3 failure is understood and preserved; the V3-B2 branch remains a local prototype and is not yet a coherent, frozen host package. At the parent-project level, RDINP V0.4's resource-composition core is the existing candidate, while its real two-host `BOUNDED_OFFSET` gate is still pending. The latest local work has completed a V0.4/V3-B2 evidence crosswalk and identified clock-gate semantics/readiness items for owner review. The next milestone is to resolve those decisions and, separately, finish the V3-B2 package-consistency review. It is not another remote run or a second resource-negotiation implementation.

## Confirmed V2 failure evidence

- V2 attempt 3 captured 204 PCAP records; tcpdump reported 204 captured, 204 received by filter, 0 dropped.
- The capture contains six initial IPv4 fragments (MF=1, offset=0, length 1,500) and no non-initial fragments.
- The port-only filter is consistent with omitting non-initial fragments; the strict parser correctly rejects the first fragment.
- Client→server finalize requests were 14,405–14,425 application bytes; server→client acknowledgements were 2,940–2,970 bytes.
- Thus application completion and healthy tcpdump counters did not imply complete, valid capture evidence. The old attempt remains failed and unchanged.

## Local candidate progress

- A candidate interface separates BEGIN, 25 indexed SAMPLE operations, COMMIT, certificate chunk GET, and ABORT.
- The disposable host prototype raises probeId to the 73-character bound implied by studyRunId (40) + separator (1) + trialId (32).
- It uses 351 raw bytes per certificate chunk, at most 187 chunks for a 65,536-byte certificate, and tests a 997-byte maximum-identity chunk response under the 1,000-byte application ceiling.
- The current size and copy-count arithmetic is documented in the wire draft; the former 384-byte/171-chunk v8 values are not compatible with it.
- The local vector generator now checks the legal maximum identity and every listed response-reason variant for all ten message types against both the fast validator and closed JSON Schema. Its candidate ledger is reproducible from the current schema and generator: maximum canonical payload is 997 bytes (`B0_CERTIFICATE_CHUNK`), leaving 3 bytes under the application cap. This is an exact software serialization result for this branch, not an MTU/PMTU result.
- The 959.83312 ms GET projection now has a separately tested one-input-at-a-time sensitivity table: nominal 40.16688 ms slack is consumed at about 120.083 ms one-way delay, 17.335 Mbit/s uplink, 9.211 Mbit/s downlink, or 240.167 ms combined endpoint work if all other nominal assumptions remain fixed. These break-even values do not define a joint safe region or replace target measurements.
- The B=2 triplicate-copy lemma is directly stated and checked over all 32,768 binary loss words across five contiguous operation groups; 10,609 words satisfy the global max-run bound, and every three-copy group has a delivery in each such word. This verifies the finite combinatorial model only, not a wireless-channel loss process or an on-host relay.
- A local conditional GET-phase calculation for 187 chunks is 959.83312 ms under explicit 100 ms one-way delay, 100 ms server batch work, 100 ms client work, 25 Mbit/s uplink, 10 Mbit/s downlink, 997-byte chunk response, and 48-byte IPv6/UDP overhead. The margin to 1,000 ms is 40.16688 ms. The assumptions are not measured on target hosts, so this is a warning and budget exercise, not a runtime guarantee.
- Process restart does not restore transfer, nonce, or issuer state. The hash ledger is not a protocol-state recovery log. An interrupted attempt must remain failed/incomplete unless a separate durable recovery design is approved.
- No cryptographic sender authentication is added; message hashes provide integrity binding only.
- Code review also confirms the server candidate does not bind v3b2 requests to the UDP source endpoint that received the challenge. The client checks its configured response peer, but neither that check nor SHA-256 is server-side peer authentication. See [trust-boundary review v1](v3b2-trust-boundary-review-v1.md).
- The same review now includes parameterized per-message-auth sizing: example proof/key-ID envelopes reduce chunks to 300/273/240 B, raise full-certificate chunk counts to 219/241/274, and produce 1.072/1.148/1.262 s modeled GET bounds before crypto CPU cost. These are sizing scenarios, not a selected scheme or measured performance.

## Version consistency blocker

The root-level v3b2 v8/v11 candidate and its wire-vector/model artifacts use probeId<=32, 384-byte chunks, and at most 171 chunks. This host-integration prototype uses probeId<=73, 351-byte chunks, and at most 187 chunks. Their schemas, wire vectors, plan hashes, resource counts, capture formulas, and manifests must not be mixed.

The prototype's current qualification-plan and cloned host runner are not a new preregistration. The old V2 evidence, v8 plan, v11 manifest, and prior archives have not been changed.

## Freeze gates

1. **Prototype sub-gate completed:** the current schema branch has generated maximum vectors for the 73-character identity and 351-byte chunks, with a checked ledger and local regression tests. This does not close G0: select/freeze one coherent package version, then regenerate the vectors and every dependent hash from that package source.
2. Recompute the full finite-loss/deadline model and decide whether the 1,000 ms GET ceiling has sufficient margin or needs revision.
3. Regenerate the 15-trial candidate plan, collector/digest capacities, per-trial and aggregate fault/capture formulas, schemas, manifests, and source/build hashes from the same selected version.
4. Integrate the endpoint adapter and evidence hooks into a fresh disposable copy of the actual Linux and Windows runners; do not modify the failed V2 package or evidence.
5. Run offline regression/vector tests on the intended Windows and Linux Python runtimes. Verify the exact capture filter against IPv4 fragment fixtures, then separately establish bidirectional effective PMTU, queue/buffer behavior, processing/service assumptions, and bounded process termination.
6. Obtain human review and explicit user coordination before deployment or any formal cross-host run.

## Relationship to the parent RDINP V0.4 candidate

The parent workspace already has a substantially developed V0.4 composition core. Its freeze record reports the core candidate/root-registry integration complete, with Day60 single-host evidence and the security/interoperability gates admitted; it still lists the real two-host `BOUNDED_OFFSET` clock qualification as pending. That clock gate uses the V0.4 `BOUNDED_OFFSET_INTERVAL` schema and cross-host plan. This v3b2 branch instead transports a 25-sample V3-B0 candidate certificate using its own 351-byte/187-chunk schema. The two wire contracts and evidence claims are not interchangeable.

As a local-only reconciliation check on 2026-09-24, 97 selected V0.4 reference/model/security/timing unit tests and 44 V3-B2 prototype tests passed. These are software checks only: no cross-host clock qualification or V3-B2 host matrix was run. See [the V3-B2-to-V0.4 reconciliation note](v3b2-to-resource-intent-pilot-design-v0.md) for exact schema/test mapping and current interpretation.

The subsequent static reconciliation confirms that V0.4 already contains the resource-offer, atomic bundle, durable decision/recovery, and security work; no second generic resource protocol is justified by this branch. It also found that the V0.4 `BOUNDED_OFFSET` host gate is not yet end-to-end host-run-ready from the checked-in artifacts: intended trust boundary, certificate freshness anchor, same-certificate negotiation binding, bounded probe-server termination, and orchestration/evidence validation still need owner review. No V0.4 frozen source/schema was changed, and no host command or formal run was started. The next stage is therefore **owner decision and versioned gate design**, not another resource-protocol implementation or an unsupervised host run.

## Research artifacts and verification boundary

- [Wire protocol draft v1](v3b2-wire-protocol-draft-v1.md)
- [Research design and preregistration gates v1](v3b2-research-design-and-preregistration-gates-v1.md)
- [6G intent-protocol relevance and claim boundary](6g-intent-protocol-relevance-bridge-v1.md)
- [V3-B2 trust-boundary code review](v3b2-trust-boundary-review-v1.md)
- [V0.4 bounded-offset gate decision brief](V0.4-BOUNDED-OFFSET-待决事项-v0.md)
- [V3-B2 to V0.4 reconciliation and static gate audit](v3b2-to-resource-intent-pilot-design-v0.md)
- [Updated size/deadline calculation candidate v1](v3b2-size-deadline-calculation-candidate-v1.json)
- [Maximum canonical wire-vector ledger candidate v1](v3b2-wire-vector-ledger-candidate-v1.json), reproducibly checked by [the vector generator](build_v3b2_wire_vector_candidate.py) and [its tests](test_v3b2_wire_vector_ledger_candidate.py)
- [Earlier host splice map](host-runner-patch-map-v1.md)
- [Earlier prototype status v3](host-integration-status-v3.md)

The local prototype suite has 44 passing tests: the earlier software/clone/design checks plus the maximum-vector ledger checks (including a semantic check that the 997-byte full chunk is a reachable penultimate chunk), targeted fast-validator/schema mutation differential coverage, lexical float rejection before state mutation, deadline and hypothetical per-message/session-authenticator size consistency, and a five-group exhaustive B=2 copy-loss check. Its localhost diagnostic reported a 2,303-byte candidate in 7 chunks and a largest observed payload of 961 bytes. The synthetic maximum-certificate test passed, including the 997-byte legal maximum-identity chunk response. These are software/loopback checks only, not target WCET, PMTU, capture, or cross-host evidence. No Windows/server formal runner, namespace, tcpdump capture, privileged operation, or remote command was started for this revision.
