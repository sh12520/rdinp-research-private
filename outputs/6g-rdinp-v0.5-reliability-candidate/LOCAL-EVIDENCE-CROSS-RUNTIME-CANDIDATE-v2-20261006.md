# Independent Node resource co-record audit — candidate v2

Date: 2026-10-06. Status: `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`.

This is a local, read-only evidence checker extension, not a frozen protocol,
production Schema revision, experiment, or host qualification. The v1 checker,
archive Schema, Python auditors and historical reports remain unchanged.

## Interface and scope

`local_evidence_bundle_node_v2.js` exports `auditBundle(raw, externalDigest=null)`.
The CLI reads the existing canonical v1 archive from stdin, accepts an optional
original archive JCS digest as its first argument, and returns JSON with exit
code 0 for valid local co-records or 1 for failure. Input cap remains 16 MiB.
No source database, Python invocation, network, SQL execution or resource
mutation is performed by Node. The v1 Node dependency is pinned by exact SHA-256.

Acceptance scope is
`BUNDLE_WIRE_IDENTITY_MANIFEST_AND_RESOURCE_CORE_V2`. The checker first requires
all v1 archive structure, byte identity, supplied arrival/attempt co-record and
selected manifest checks, then additionally checks the supplied snapshot:

- Physical CPU/bandwidth capacity against the sum of all `RESERVED` and
  `CONFIRMED` rows. Accumulation uses `BigInt`; inputs individually fitting the
  safe-integer range do not imply their sum fits it. `EXPIRED` is excluded.
- Admission capacity is no greater than physical capacity. Existing allocations
  are **not** required to fit a subsequently reduced admission capacity.
- Rejected rows have no allocated resources; allocated rows have positive
  resources and reservation/token/epoch identities; reservation IDs are unique.
- Receipt body, stable context and original COMMIT fingerprint are jointly
  present for confirmed rows or whenever any receipt artifact exists. Receipts
  occur only in confirmed/expired states. Every supplied durable receipt binds
  its stored offer, original offer context/digest, commit fingerprint, result
  context/body/digest and row identities. Both committed and expired
  non-application receipts have positive fixtures and corruption controls.
- Configured lease duration equals the supplied plan. An outstanding reserved
  lease exceeds the local cleanup budget only when
  `auditNowServerNs > leaseUntilServerNs + resourceReleaseBudgetMs * 1000000`;
  equality is allowed. This is a snapshot check, not execution of cleanup.
- Duplicate guarded resource events are rejected across all supplied negotiation
  rows. Selected committed negotiation effects are exactly reserve then commit;
  selected rejection has exactly its rejection event. Event sequences increase,
  server record timestamps do not regress, and event details bind selected
  allocation/lease/epoch or reservation/token/rejection reason. Equal record
  timestamps are allowed.

On successful checks, `resourceCoreReplayed`,
`ledgerGlobalInvariantsReplayed` and `resourceEventOrderReplayed` are true. Here
“global invariants” means the explicitly listed all-row consistency checks of
the existing resource inspector, **not every possible protocol invariant**.
`resourceSummary` reports active usage, resource epoch, receipt count, selected
effects and `integerAccumulation=EXACT_BIGINT`.

## Differential evidence and limits

The v1 coverage sentinel changes a selected COMMIT event record timestamp to
precede the reservation, then recomputes the snapshot projection, manifest and
archive hashes. v1 Node accepts this internally rehashed archive; the Python
audit rejects it. v2 Node now rejects it too. A valid self-hash is not origin
authentication, and an external digest is useful only when its original value
was independently retained or trusted.

Tests also explicitly obtain `RESOURCE_OFFER` for a neighboring negotiation,
assert `RESERVED`, and cover exact physical-capacity acceptance and one-unit
CPU/bandwidth overflow. The earlier v1 neighboring-capacity fixture is valid:
successful reservation advances `next_token`, **not** `resource_epoch`, so
copying its initial observed epoch still yields a new offer in that fixture.
An initial hypothesis during this v2 work that the historical neighbor had
instead been rejected was falsified by execution and withdrawn. The historical
test/report has not been rewritten. A separate unequal-epoch fixture covers
resource-free rejection without confusing it with the over-allocation test.

These checks do not authenticate the database, verify signatures, prove actual
resource mutation or linearization instants, qualify clocks, bridge client/server
time, or qualify future network loss. Node still does not implement the complete
wire-message Schema, protocol phase/trace timing or finite loss-bound evaluation.
Accordingly `fullPythonAuditEquivalent`, `wireMessageSchemaValidated`,
`protocolTimingReplayed`, `finiteLossBoundsReplayed`,
`archiveSourceAuthenticated`, `signatureVerified`,
`resourceEffectsIndependentlyVerified`, `serverClockQualified`,
`traceToServerTimeBridgeVerified`, `eventTimestampIsEffectLinearization`,
`futureLossBoundQualified`, `hostEvidenceQualified` and `fullProtocolQualified`
remain false. Known-terminal consistency never upgrades UNKNOWN or
RECOVERY_REQUIRED into cross-end rejection/commit certainty.

A fixture with observed response loss exceeding its assumed bound can still
have consistent records: Python reports that finite-bound failure, while Node
keeps its loss-evaluation flag false. “Valid archive” is not “bound held” or
“protocol qualified.” Neighbor offers without receipts do not acquire complete
wire authentication, state-history completeness or cryptographic provenance
from this checker.

## Reproduction and continuation

From this candidate directory:

```powershell
D:\Anaconda3\python.exe -B -m unittest tests.test_local_evidence_bundle_node_v2 -q
D:\Anaconda3\python.exe -B -m unittest discover -s tests -q
```

Results and exact new/retained artifact hashes are recorded separately in
`local-evidence-cross-runtime-test-report-v2-20261006.json`. These are local
unit/consistency tests using temporary synthetic ledgers, not formal experiments.

Next safe local step: versioned independent phase/trace/timing/loss checking with
explicit differential scope controls. D1–D11, real D/Rmax bounds and formal
cross-host qualification remain owner/evidence dependent; no choices, production
enums, production Schema or experiment authorization are changed here.
