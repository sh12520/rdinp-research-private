# Unified local signed evidence conformance entry point — v1 candidate

2026-10-06. `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`. A versioned local
composition interface, not owner approval, a protocol endpoint or a release.
The final goal remains `../rdinp-final-goal-v1-20260924.md` in its full scope.

## Callable interface

```python
from cross_runtime_signed_evidence_v1 import audit_cross_runtime_signed_evidence_bytes

result = audit_cross_runtime_signed_evidence_bytes(
    bundle_raw,                       # canonical local evidence bundle bytes
    bindings_raw,                     # canonical untrusted caller key bindings
    expected_bundle_sha256=None,      # optional externally supplied JCS digest
    expected_bindings_wire_sha256=None # optional exact key-input wire digest
)
```

No input paths, source database handles, URLs, remote scripts or private keys
are accepted. The same byte buffers and external digest values are sent to the
pinned Python signed archive v2 and independent Node signed archive v1. Node is
invoked via `signed_evidence_node_runner_v1.js`, resolved local executable and
explicit argument list (`shell=False`); caller `NODE_OPTIONS` preload settings
are removed. This neither authenticates the runtime executable nor proves an
uncompromised process. File hashes protect expected on-disk source bytes, not
the absence of loaded-module/runtime tampering or read-to-execution races.

Both auditors must pass. There is **no Python-only or Node-only success
fallback**. A missing Node executable, process error/timeout, invalid JSON,
duplicate result key or exit/result disagreement fails closed. The local timeout
is 30 seconds, not `D`, `Rmax`, `C`, `V` or a qualified protocol deadline. Archive
and caller-binding inputs are capped at 16 MiB/128 KiB; the Node bridge caps its
Base64-wrapped input at 24 MiB. The 16 MiB stdout check is after process capture,
not an adversarial-process memory-isolation guarantee. These are local tool
limits, not party count, MTU, network bounds or an online admission policy.

## What is joined and compared

The existing closed schemas, byte/manifest identity, stable resource decisions,
attempt histories, actual-send loss lists, declared phase timing and resource
co-record checks remain in the child auditors. JWS, COSE and mixed-format
all-message ES256 verification are required, including dropped request and
nonselected generated response wires. Python executes its fresh temporary SQLite
replay; Node independently audits the supplied ledger rows, not SQLite effects.

The new interface compares the following explicit outputs, without assuming
the two engines have identical contracts on all possible inputs:

| Compared evidence | Required relation |
| --- | --- |
| Bundle JCS SHA-256 and caller-binding wire SHA-256 | Exactly equal |
| Unique message wire count | Equal safe integer, nonempty and equal to check-list length |
| Every message's wire digest, message ID, exact key tuple and SPKI DER digest | Equal complete ordered check lists, not merely aggregate counts |
| Signature format counts | Node counts equal recomputation from agreed per-message bindings |
| Manifest JCS SHA-256 | Python fresh replay and Node independently recomputed manifest agree |
| Request/response loss bounds in the supplied trace | Equal boolean conclusions; no future-loss extrapolation |

Node must affirm its pinned wire Schema, manifest, resource core/global
invariants/event ordering, plan arithmetic, known-terminal trace linkage,
declared timing and finite-loss layers. Each child must affirm all-message
signatures and exact caller binding matches, while preserving the correct
signature scope. Node must retain `offlineReplayVerified=false` and
`fullPythonAuditEquivalent=false` rather than claiming Python's SQLite replay.

`valid=true` means the **intersection of these pinned local known-terminal
profiles** passed and their explicitly compared outputs agreed. It is not
full-input/formal equivalence or a statement that either child has become a
general RFC 8785, JSON Schema or COSE implementation. Inputs accepted only by one
profile are rejected by the joint entry point, not silently classified as
invalid by the other profile or invalid by the protocol itself. It does not
extend the known-terminal archive contract to `RECOVERY_REQUIRED`, authoritative
not-applied recovery, same-intent N-party consensus or a live HTTP resource gate.

## Qualification and result interpretation

Successful top-level flags are `crossRuntimeAgreementVerified`,
`pythonOfflineReplayVerified`, `nodeLocalAuditVerified`, `signatureVerified`,
`messageSignaturesVerified` and `callerKeyBindingsMatched`. The signature scope
remains `ALL_REFERENCED_UNIQUE_MESSAGE_WIRES_ONLY`; plan, trace and ledger are not
cryptographically authenticated by the message signatures. `agreedEvidence`
holds the exact agreed byte identity and message-check summaries.

Trust roots, key ownership/lifetime/revocation, nonce persistence, source/capture/
loss provenance, independent resource/deadline proof, future bounds, resource
effect admission, host evidence and full protocol qualification remain false.
The entry point requires these exact false flags and pending status in both
child results; it rejects raised or missing top-level gates and raised nested
gates. Nested diagnostic child results are retained even on rejection and are
**not authorizations**; callers must not ignore the top-level `valid=false`.
Mocked raised gates, disagreements and runtime failures in the tests are
adversarial result-contract controls, not measurements of a real attack or host
qualification. Optional caller-supplied digest matches add identity checks only.

## Evidence and next uncovered interfaces

`cross-runtime-signed-evidence-test-report-v1-20261006.json` records the current
commands, exact counts and source hashes. Existing signed archive, Unicode,
Node v4 and D7 reports are preserved; old counts describe their own historical
verification scope and are not added together as independent experiments.

`PROTOCOL-CONFORMANCE-INDEX-v3-20261006.md` maps the current protocol and callable
interfaces to this composition. The request-only local Python ingress v2 still
checks **JWS only**; COSE archive support does not imply a COSE HTTP ingress or
independent Node route validator exists. A safe next local implementation task is
to close those versioned, both-format request/route interfaces with negative
tests, preserving unresolved trust/nonce admission and resource effects. Owner-
dependent expired-INTENT, timing-contract, wire-alias, multiparty, D1–D11 and real
qualification branches remain stopped. No production Schema/enumeration or
approved decision has been changed by this local composition.
