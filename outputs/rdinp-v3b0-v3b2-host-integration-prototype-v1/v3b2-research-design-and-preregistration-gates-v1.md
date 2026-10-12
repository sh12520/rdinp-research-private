# RDINP V3-B0 → v3b2 research design and preregistration gates — draft v1

Status: local research-design draft. It is not an approved preregistration, frozen package, or authorization to run the Windows/server experiment.

## 1. Current stage

The V3-B0 attempt-3 forensic diagnosis is complete. The experiment is now at **failure diagnosis → revised interface and host-integration design**. A disposable localhost prototype exercises the transfer state machine and cloned host loops, but no new protocol package has been frozen and no cross-host run has been authorized or performed.

Evidence supporting the stage assessment:

- The archived V2 failure contains 204 PCAP records and tcpdump counters 204 captured / 204 received / 0 dropped, but six first IPv4 fragments and no non-initial fragments. The strict decoder rejects the first fragment.
- The oversized V2 messages are reproduced exactly from the client/relay evidence: 14,405–14,425-byte requests and 2,940–2,970-byte acknowledgements.
- The local v3b2 prototype replaces the monolithic exchange with BEGIN, 25 indexed SAMPLE operations, COMMIT, bounded chunk GETs, and ABORT. A localhost smoke and local regression suite are software-development checks only.
- A newly exposed integration defect led to probeId<=73 and 351-byte certificate chunks. The older v8/v11 documents still bind probeId<=32 and 384-byte chunks, so a new integrated plan and hashes are mandatory.

## 2. Research gap and contribution boundary

| Gap class | Evidence or current limitation | Research opportunity |
|---|---|---|
| Method / systems integration | The prior application-level exchange completed, while its UDP datagrams fragmented and its capture filter omitted continuation fragments. | Design the message format, sender/receiver byte gates, certificate chunking, fragment-aware capture, and evidence oracle as one end-to-end contract. |
| Deterministic-deadline gap | The previous cross-host run supplies observed timing, not a WCET proof. The revised 187-chunk model leaves only 40.16688 ms under its declared 1,000 ms GET phase budget, using unverified service and processing assumptions. | Separate a conditional analytical bound from host measurements; define what happens on every deadline and commit/abort race. |
| Resource-state gap | The current candidate state machine is process-local; an event hash chain does not restore live transfer/nonce/issuer state after restart. | Bound per-session memory, operation collectors, certificate retention, and explicitly fail the attempt on process restart unless durable recovery is separately designed. |
| Evidence-validity gap | tcpdump captured/received/drop counts can all look healthy even when a port filter omits non-initial fragments. | Validate full packet identities and fragment status; require independent client/server/relay/capture reconciliation. |
| Security boundary | Current SHA-256 digests provide content binding, not sender authentication. | Keep this qualification claim narrow; specify authenticated transport/signatures as a separate security workstream before deployment. |

The contribution is not “UDP becomes reliable” or “6G deterministic service is proven.” It is a versioned, bounded application transaction plus explicit conditional loss/deadline reasoning and an evidence gate that refuses to promote incomplete or fragmented exchanges.

## 3. Provisional SMART research question

For a 25-sample V3-B0 candidate transfer over cross-host UDP, with a registered per-direction maximum burst loss B=2, an application-payload ceiling of 1,000 bytes, and a certificate bound of 65,536 bytes, can the v3b2 BEGIN/SAMPLE/COMMIT/GET/ABORT state machine:

1. keep every actual canonical datagram within the byte ceiling and produce no IP fragmentation on the measured path;
2. preserve transcript, transfer, certificate, and cross-layer evidence identity despite duplicate copies and reordering;
3. end each transfer as COMMITTED or a positively acknowledged fail-closed terminal state by its preregistered deadline, otherwise explicitly classify it as unconfirmed and invalidate the trial; and
4. satisfy the preregistered packet-count, semantic, resource, and capture gates on the selected Windows and Linux runtimes?

The question is measurable through exact message lengths/counts, certificate and transcript digests, terminal-state records, phase/trial elapsed times, queue/drop counters, PMTU/fragment observations, and identity-matched capture records. Achievability is conditional on target-host access and measured path/service/processing bounds. The question does not promise success under arbitrary UDP loss or make a generic 6G claim.

## 4. Provisional hypotheses and operational measures

| ID | Provisional hypothesis | Pass measure |
|---|---|---|
| H1 — wire bound | Every schema-valid message at legal maximum identity/certificate fields serializes to at most 1,000 UTF-8 bytes in both actual endpoint runtimes. | Differential schema/fast-validator agreement; boundary tests at 1,000 and 1,001 bytes; actual send and receive gates; maximum chunk vector currently measures 997 bytes. |
| H2 — conditional loss | For each contiguous three-copy logical request and ACK group, every loss word with no run longer than two contains a delivered copy. | Exhaustive finite loss-word model; exact relay ingress/drop/forward counters; one accepted response per logical operation without a second application-level resend group. |
| H3 — state agreement | Identical duplicate operations are idempotent; collisions do not overwrite state; COMMIT/ABORT races are linearized to one terminal truth, and uncertain outcomes are never relabeled as success. | State-machine/interleaving tests; explicit client outcome categories; exactly one candidate issue per committed transfer; no unconfirmed abort counted as ABORTED. |
| H4 — conditional deadline | Under declared path-delay, service-rate, endpoint-WCET, and queue assumptions, each bounded phase fits its absolute deadline and the whole transfer fits its fixed lease. | Reproducible model plus target measurements. The current 187-chunk projection is 959.83312 ms against a 1,000 ms GET limit, only 40.16688 ms margin; therefore H4 is not yet accepted. |
| H5 — evidence completeness | The capture and independent ledgers detect fragmentation, truncation, missing/duplicate identities, and counter disagreement. | Fragment-fixture test of the exact target BPF/libpcap path; zero fragments/truncations in a valid run; exact recomputed PCAP and relay totals. |

The 40.16688 ms projection margin is a design risk, not a pass. The one-input-at-a-time break-even values are about 120.083 ms one-way delay, 17.335 Mbit/s uplink, 9.211 Mbit/s downlink, or 240.167 ms combined endpoint work if all other nominal assumptions remain unchanged. They are not a joint safe region; simultaneous degradation can consume the budget sooner. Before freeze either demonstrate sufficient measured margin under the preregistered assumptions or revise the deadline/profile and recompute the 5-second lease, 800 ms abort reserve, per-trial deadline, matrix deadline, and all tests. The 1,200 ms GET option yields a modeled 240.167 ms margin and 600 ms lease slack; its one-parameter break-even values are about 220.083 ms one-way delay, 6.861 Mbit/s uplink, 6.613 Mbit/s downlink, or 440.167 ms combined endpoint work if other assumptions are held fixed. As a design-review preference only, 1,200 ms is more defensible than 1,000 ms because it adds 200 ms modeled headroom while retaining a 600 ms nominal lease reserve. It remains unselected and still requires target evidence; neither profile has a proven runtime guarantee.

## 5. Candidate experimental method

Use a staged mixed method; do not jump directly from a localhost smoke to a qualification claim.

1. **Forensic baseline (complete):** preserve V2 attempt-3 evidence; correlate raw PCAP records, fragment flags, relay payload lengths, client events, and parser failure. Never modify or relabel the failed archive.
2. **Interface and model (in progress):** the current disposable 351-byte/187-chunk branch now has a schema-checked maximum canonical vector ledger for all ten message types and listed response variants; the maximum is 997/1,000 bytes. Its 187-chunk deadline arithmetic, one-input sensitivity calculations, and finite B=2 copy-group proof/model are reproducible. A five-group exhaustive model checked all 32,768 possible loss words. Selection/freeze remains open because the whole-source package, trial plan, hashes, and 40.17 ms modeled GET margin have not been reconciled or qualified. Keep the 384-byte/171-chunk v8 branch separate.
3. **Software verification (local only):** maximum identity/certificate vectors; targeted schema-versus-fast-validator mutation differential checks over all generated legal variants; integer-token/float rejection at the raw wire boundary; hypothetical per-message and session-authenticator size/deadline/inventory arithmetic; closed-schema rejection of the hypothetical auth fields; duplicates/reordering/collision; missing sample; digest failure; one ACK copy; loss-boundary cases; COMMIT/ABORT interleavings; collector-capacity boundary; process-restart fail-closed classification; cloned host loopback. The current complete local suite is 44/44 green; it does not replace target-runtime or instrument evidence.
4. **Cross-runtime offline review:** run the versioned static/vector/package suite on the actual Windows and Linux Python runtimes as an ordinary non-experiment check. Do not install dependencies during a gated run. If any required dependency or test is unavailable, stop and report; do not silently skip.
5. **Instrument/readiness review:** independently verify the actual sendto and receive gates, effective socket buffers and queue/drop counters, process ownership/termination, bidirectional effective PMTU, fragment-inclusive capture BPF using a fixture, and the declared delay/service/WCET assumptions. A readiness check is not a matrix run.
6. **Preregistered cross-host experiment (not authorized yet):** a candidate 15-trial matrix retains five scenarios × three repetitions: NO_LOSS, PROBE_RESPONSE_B2, FINALIZE_GLOBAL_B2, COMPOSED_B2, and ABORT_B2. The intended distribution is 12 COMMITTED and 3 ABORTED. This layout is inherited from an older unfrozen candidate and may be retained only after its transfer count, evidence formulas, and implementation are regenerated against the 351-byte/187-chunk interface.
7. **One-shot validation and report:** validate exact trial identities, phase and terminal counts, digests, deadlines, fault counters, PCAP fragments/truncation, and all ledger joins. Any invalid or uninterpretable trial stops that attempt; preserve evidence and require a new version/preregistration for a future attempt.

The analytical model and experiment answer different questions. Exhaustive finite loss words can prove the B=2 copy-group lemma. A deadline equation proves only a conditional upper bound if its service/WCET/delay assumptions hold. Cross-host measurements characterize the selected hosts/path; a small matrix does not prove a population-wide or universal wireless guarantee.

## 6. Candidate plan arithmetic to regenerate

At the 351-byte chunk size:

- Maximum chunks: ceil(65,536 / 351) = 187.
- Per successful transfer: 27 + C logical operations; at maximum, 214.
- Per successful transfer: 3(27 + C) request datagrams and the same number of server ACK datagrams; at maximum, 642 per direction.
- Combined successful transfer datagrams at maximum: 6(27 + C) = 1,284.
- BEGIN→ABORT-only planned trial: 2 logical operations; 6 request copies and 6 response copies.
- Candidate 15-trial registry maximum: 12 × 214 + 3 × 2 + one emergency post-reassembly ABORT reserve = 2,575 client collectors.
- Candidate server request-digest maximum: 15 × (27 + 187 + 1) = 3,225, below the prototype cap of 4,000.

These figures describe logical operations and physical copies, not a complete PCAP formula. Capture totals depend on the exact interface, relay drop placement, and whether the capture point sees ingress, forwarded, or both directions. Rebuild those formulas from actual runner topology and frozen trial rows; never transplant them from the 384-byte plan.

## 7. Freeze blockers and next work packages

| Gate | Required output | State |
|---|---|---|
| G0 — single-source version | One coherent schema, endpoint, vectors, model, plan, tests, and manifest; no mix of 384/171 and 351/187 branches. | BLOCKED; current prototype vectors are internally reproducible, but the complete package source/plan/hash set is not one frozen version |
| G1 — semantics | Reviewed duplicate/ACK rules, nonce binding, COMMIT/ABORT race, restart policy, unknown outcome, and certificate-retention boundary. | Candidate specified; independent review pending |
| G2 — resource/deadline budget | Recomputed 187-chunk GET and whole-transfer bounds with defensible margin; exact collector/digest/cache capacity tied to actual trial rows. | BLOCKED; current modeled GET margin ≈40 ms |
| G3 — host integration | Updated actual Linux/Windows runners, ledgers, failure markers, capture parser, relay formulas, and one-shot wrappers. | BLOCKED; only a disposable cloned-host smoke exists |
| G4 — cross-runtime and instruments | Target-runtime static suite, serializer agreement, PMTU, fragment-fixture BPF check, queue/buffer and bounded-exit evidence. | NOT RUN |
| G5 — freeze and authority | Recomputed hashes, immutable preregistration, human review, fresh output roots, and explicit coordination/authorization. | NOT READY |

Next local work should be: (a) resolve whether the 40.17 ms conditional GET margin is defensible or revise the phase/lease budget; (b) regenerate a single-source 15-trial plan and every operation, collector, relay, and PCAP formula against the chosen profile; (c) bind all plan/schema/source hashes into a new disposable host clone; and (d) close the restart, PMTU, fragment-fixture, and cross-runtime review gaps. The current vector ledger is available at `v3b2-wire-vector-ledger-candidate-v1.json` and its four consistency tests, plus the sensitivity-model check, are included in the 38-test local suite, but these checks do not close target-runtime/instrument gates. Only after G0–G4 pass should a frozen review package be produced. Remote formal execution remains a separate user-coordinated step.

## 8. Local source basis

This draft is grounded in the preserved V2 attempt-3 root-cause analysis, the v3b2 closed schema/reference model, the host-runner patch map, and the local V3-B0/v3b2 prototype status. The draft does not alter V2 evidence, the older v8 plan, manifests, source hashes, or any host runner.
