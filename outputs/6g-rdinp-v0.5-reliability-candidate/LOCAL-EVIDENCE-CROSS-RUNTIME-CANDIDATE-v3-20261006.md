# Independent Node declared timing and finite loss audit — candidate v3

Date: 2026-10-06. Status: `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`.

This version extends the resource co-record checker v2 without rewriting v1/v2
code, reports, archive Schema, Python auditors or raw experiment evidence. It
does not freeze D1–D11, production enums, parameters or protocol semantics.

## Interfaces

`negotiation_semantics_node_v1.js` exports:

- `auditPlan(plan)`: closed candidate plan fields/constants, phase ordering and
  request/response families; exact arithmetic and configured deadline budgets.
- `auditTrace(plan, trace, planSha)`: the same plan checks plus closed trace
  fields and declared shared-monotonic-clock semantic checks. `planSha` must be
  a SHA-256-shaped digest. In this pure value API it is caller supplied, not
  authenticated or derived from bytes by the function.

`local_evidence_bundle_node_v3.js` exports
`auditBundle(raw, externalDigest=null)`. Its CLI reads an existing canonical
archive v1 from stdin and optionally an independently retained original archive
digest as its first argument. JSON output and exit code 0/1 indicate local
acceptance/rejection. The wrapper derives the plan digest from the archive's
previously checked exact wire bytes and calls the semantic API. Node invokes no
Python, database, network, SQL, deployment or resource mutation. The v2 and new
semantic dependencies are pinned to exact SHA-256 bytes; v2 retains its v1 pin.

The bundle scope is
`BUNDLE_RESOURCE_KNOWN_TERMINAL_DECLARED_TIMING_FINITE_LOSS_V3`.
Existing archives still cover known committed/rejected terminals only. The pure
trace API also checks assumption-exceeded and recovery branches; a valid such
trace is **not** a known remote outcome and cannot be upgraded into an accepted
known-terminal archive. Recovery data/archives need their own explicit contract.

## Plan and declared trace semantics

For each of the four phase policies, the checker evaluates
`A_i=(Bq_i+1)(Br_i+1)` and
`G_i=(A_i-1)R_i+C_i`; the configured phase deadline must strictly exceed `G_i`.
Computed products and sums use `BigInt` and fail above the cross-runtime exact
integer range before numeric conversion. Overall/rejection deadlines must
strictly exceed their registered phase deadlines plus allowed transitions;
wire budgets equal twice the summed configured attempts. Shared-clock lease
and release-budget arithmetic is checked, but remains an open lease proof.

Trace phases form an ordered prefix. The first starts at zero; later phases
start from prior completion through its transition budget, inclusively. A
successful completion is at or after its start and last declared scheduled
send, and **strictly before** its phase deadline. The known terminal is at or
after the last phase completion and **strictly before** its branch deadline.
Exact-cutoff success is rejected. A local assumption timeout cannot precede its
phase deadline; UNKNOWN and recovery dispositions cannot masquerade as a known
reject/commit. Matching completed commit receipts cannot be relabeled recovery.

The wrapper binds trace response attempts, result kinds and digests to selected
message bytes, checks INTENT/COMMIT replay identity and business result equality,
requires distinct INTENT vs COMMIT operation/request identities, and binds the
COMMIT to the replay-confirmed offer and committed receipt. Egress attempt
ordinals do not regress. New attempts use distinct signature-object bytes;
cross-phase request/selected-response message IDs and nonces do not collide.
These are structural checks, **not cryptographic signature verification**.

## Finite supplied loss streams

Each phase's supplied request sends and generated-response sends are evaluated
separately, at exact negotiation/operation/phase/plan/direction scope established
by the existing byte-identity and exact delivered-request multiset join.

- Every repeated identical request send remains a separate loss observation.
- A dropped request generates no response-send observation. Missing responses
  are not invented and counted as response loss.
- Response order follows supplied arrival/response egress entries. Ordinary
  request-arrival reordering is allowed, not sorted into attempt order.
- Loss runs are not concatenated across replay phases. One response per arrived
  request and no network duplication remain the existing candidate assumptions.
- `requestLossBoundsHeldInGivenTrace` and
  `responseLossBoundsHeldInGivenTrace` are observed finite predicates. They can
  be false in an internally consistent archive. `valid=true` does not imply
  either bound held, let alone a future hard-bound qualification.

`protocolSummary.phaseResults` reports actual send counts, distinct attempts,
additional same-attempt sends, maximum consecutive losses, configured bounds,
observed predicates and the `2A_i` datagram budget comparison.

## Verification and remaining scope difference

Tests compare independent Node decisions/predicates with existing Python
auditors, including all 289 pairs in the existing candidate bound range
`Bq,Br=0..16`. This is a local arithmetic unit-test grid, **not a formal network
experiment matrix or authorization to freeze those bounds**. Negative controls
cover formula/overflow, strict phase and terminal cutoff, phase transition,
trace-to-message digest binding, timeout/recovery, attempt regression and
signature-object reuse. Repeated-send/request-loss/response-loss fixtures,
phase-local loss runs and reordered arrivals are also covered.

A coordinated self-rehash of a trace that completes at its phase deadline was
accepted by Node v2 but rejected by Python. v3 now rejects it too.

There is still an executable coverage-difference sentinel: add an unregistered
top-level field to a **dropped, nonselected** request and recompute archive hashes.
Node v3 accepts the semantic co-records; Python rejects the message Schema.
This is expected remaining scope, not equivalent full conformance. Accordingly
`wireMessageSchemaValidated=false` and `fullPythonAuditEquivalent=false` remain.

On successful v3 local audits, `planArithmeticReplayed`,
`knownTerminalTraceMessageBindingReplayed`, `protocolTimingReplayed` and
`finiteLossBoundsReplayed` are true, with
`protocolTimingScope=DECLARED_SHARED_MONOTONIC_TRACE_CANDIDATE`. The resource
co-record flags from v2 are retained. In particular, timing replay is consistency
of **declared** schedule/trace values, not independently captured real time.

`deadlineIndependentlyVerified`, `captureProvenanceVerified`,
`lossObservationProvenanceVerified`, `archiveSourceAuthenticated`,
`signatureVerified`, `resourceEffectsIndependentlyVerified`,
`serverClockQualified`, `traceToServerTimeBridgeVerified`,
`eventTimestampIsEffectLinearization`, `futureLossBoundQualified`,
`hostEvidenceQualified` and `fullProtocolQualified` remain false.

## Reproduction and next step

From this candidate directory:

```powershell
D:\Anaconda3\python.exe -B -m unittest tests.test_local_evidence_bundle_node_v3 -q
D:\Anaconda3\python.exe -B -m unittest discover -s tests -q
```

Exact results, new artifact pins and retained historical pins are in
`local-evidence-cross-runtime-test-report-v3-20261006.json`.

Next local implementation: pinned independent full message-Schema validation
and negative controls starting from the dropped-request sentinel. Keep owner
choice and real D/Rmax/host qualification branches stopped; neither successful
local tests nor the pure recovery trace checker fills those missing gates.
