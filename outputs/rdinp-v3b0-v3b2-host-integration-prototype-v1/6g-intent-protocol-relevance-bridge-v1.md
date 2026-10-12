# Relation of the V3-B2 host study to 6G agent intent negotiation — note v1

Status: local research-positioning note. This is not a protocol specification, a resource-negotiation implementation, or evidence that the 6G research question has been solved. Read it together with the parent workspace's RDINP V0.4 draft, which already contains a substantially developed resource-negotiation candidate; this note describes the boundary of the V3-B2 clock-transfer branch, not a claim that the thesis lacks a resource protocol.

## 1. Why this sub-study exists

The parent research question is how agents can negotiate resource-feasible intents with bounded completion time and consistent outcomes under unreliable wireless conditions. The V3-B0/V3-B2 work currently underway is narrower: it repairs and qualifies a two-host clock-certificate finalization exchange whose oversized UDP messages were fragmented and incompletely captured.

The clock study is therefore a **transaction-mechanism and measurement-instrument sub-study**. It exercises bounded messages, duplicate handling, evidence binding, commit/abort outcome reporting, and capture integrity. It does not negotiate radio, compute, or network resources and cannot be presented as a 6G intent-negotiation result.

## 2. Reusable transaction pattern (not a literal field mapping)

| Current clock-transfer phase | Potential reusable idea for a later intent protocol | What the current study does not establish |
|---|---|---|
| `BEGIN` binds run/trial/nonce and transcript digest | Prepare a versioned negotiation context and bind the proposal/evidence snapshot | No intent semantics, resource vector, policy authority, or reservation is created |
| Indexed `SAMPLE` messages | Transfer bounded, independently checkable observations | Observations are clock probes, not wireless load, capacity, or QoS measurements |
| `COMMIT` validates the transcript and issues one candidate | Atomically decide a proposal and bind one agreement identifier | No multi-agent resource admission, capacity conservation, fairness, or competing-offer arbitration is tested |
| Chunked certificate `GET` | Retrieve a bounded agreement/evidence object without a giant datagram | No agreement token or network-slice reservation is issued |
| `ABORT` returns an explicit terminal state | Make failure/uncertainty explicit; never relabel unknown as rejection or success | It does not roll back an external resource reservation; process restart is not recoverable |

The transferable abstractions are: closed message schemas; canonical byte bounds; identity-bound idempotency; indexed bulk transfer; fixed local-monotonic deadlines; explicit `COMMITTED`/`ABORTED`/`REJECTED`/`EXPIRED` outcomes; and evidence that reconciles application events with packet capture. These are candidate design patterns, not a completed intent protocol.

## 3. Claims that remain out of scope

Even a successful future V3-B2 host qualification would not show:

- that requested radio/compute/bandwidth resources were available or atomically reserved;
- that simultaneous agents cannot overbook shared capacity or starve one another;
- that a negotiation among three or more agents converges or terminates;
- that mobile-agent discovery, handover, or changing topology is correct;
- that the finite `B=2` packet-loss model describes a deployed wireless channel;
- that the current SHA-256 digests authenticate a peer (they bind content but are not signatures/MACs);
- that the server authenticates the UDP sender or binds a v3b2 transfer to the source endpoint that received the challenge; the client checks its configured response peer, but the server-side candidate does not retain that challenge peer;
- that this implementation meets target-host WCET, a 6G QoS contract, or hard real-time guarantees.

## 4. Research bridge after the transaction mechanism is qualified

Do not automatically create a second resource-proposal experiment by replacing the clock-certificate payload. The parent workspace already contains RDINP V0.4 signed intent offers, resource bundles, deterministic OFFER windows, durable multi-agent decisions, and resource/timing/security studies. The next action is a versioned, read-only crosswalk between that V0.4 candidate and the V3-B2 transport/evidence findings. In particular, V0.4's `BOUNDED_OFFSET_INTERVAL` clock certificate and cross-host experiment plan are not the same wire contract as V3-B2's 25-sample V3-B0 finalization object.

Only if the crosswalk identifies a concrete uncovered property should a separate preregistered experiment be proposed. If that condition is met, the candidate resource model should define, at minimum:

1. a resource vector with explicit units and a capacity snapshot/version;
2. a lease/expiry rule using each agent's local monotonic deadline without comparing clock epochs;
3. a deterministic admission rule for concurrent proposals and a conflict/tie-break policy;
4. a commit token that binds the exact accepted vector, policy version, participants, and expiry;
5. a release/abort rule with an observable, single terminal outcome;
6. properties checked under bounded loss and capacity changes: no over-allocation, agreement on the committed vector, and either commit or fail-closed termination by the deadline.

These remain review prompts, not assumptions to retrofit into either existing package. Any resulting claim needs its own state-machine proof, resource-conservation oracle, preregistration, and experiment. The V3-B2 clock-transfer branch remains an engineering sub-study, while the V0.4 resource-negotiation candidate has its own independent evidence and still-pending gates.

The next useful step is the read-only reconciliation with the existing [RDINP V0.4 resource-intent work](../6g-rdinp-v0.4-draft/README.md), captured in [the V3-B2-to-V0.4 reconciliation note](v3b2-to-resource-intent-pilot-design-v0.md). The earlier generic message names in that note are illustrative only; V0.4 remains the more developed resource-negotiation candidate and must not be forked into a competing API without a documented evidence gap.

## 5. Current interpretation

The V3-B2 work can support the thesis by isolating and testing a hard subproblem—bounded, idempotent, evidence-complete transaction finalization over unreliable datagrams. It cannot substitute for the thesis's core mechanism: resource sensing, multi-agent agreement, and deterministic admission under dynamic resource state. Keep these result classes separately named in reports and future manifests.
