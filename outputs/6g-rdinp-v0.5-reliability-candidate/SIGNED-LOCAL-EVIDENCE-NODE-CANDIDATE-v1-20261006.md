# Independent Node signed local evidence join — v1 candidate

2026-10-06. `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`. Neither an approved
protocol release nor real-network evidence. Historical snapshots are unchanged.

## Interfaces and exact scope

`signed_local_evidence_bundle_node_v1.js` exports:

```js
auditSignedBundle(bundleBytes, callerKeyBindingsBytes,
                  expectedBundleJcsSha256 = null,
                  expectedBindingsWireSha256 = null)
```

Inputs are byte `Buffer`s. The caller bindings use the unchanged, closed,
SHA-256-pinned `local-message-key-bindings-v1.schema.json` contract. Their exact
bytes must be scalar-Unicode/safe-integer JCS. The local input limit is 128 KiB,
with 1–16 entries; these limits do not set topology, protocol party count, MTU,
or qualified execution time. Only caller-supplied P-256 **public SPKI PEMs** are
accepted; Node's ability to derive public keys from private PEMs is explicitly
excluded by this interface. No private keys are requested, stored, or emitted.

The key identity is the complete tuple
`(agentId, role, kid, alg, format)`, not `kid` alone. Duplicates, missing bindings,
unused extras, swapped keys and unsupported algorithms reject. A sender may use
both formats only with both exact, actually used bindings. The finite local
Schema checker covers the keywords in the pinned caller Schema; it is not a
generic Draft 2020-12 implementation. Validation consumes the same Schema buffer
whose hash was checked, without a second unpinned read.

The join first requires all of Node archive auditor v4: closed wire-message
Schema checks; exact archive/manifest/attempt identity; declared timing and finite
loss checks; known-terminal message/offer links; and resource/audit co-record
constraints. It then verifies **every unique referenced message wire**, including
dropped requests and nonselected generated responses. Plan and trace wires are
excluded from message-signature checks, not mistaken for signed inputs. A
structural/resource rejection cannot be bypassed by valid message signatures.

Both `JWS-COMPACT-DETACHED` and `COSE-SIGN1-DETACHED` are supported with ES256.
Mixed-format archives are covered. The existing independent Node JWS primitive
is reused. The new `security/verify_cose_es256_node_v1.js` exports:

```js
verifyEs256Cose(messageBytes, callerPublicKeySpkiPem, expectedKid) // boolean
```

It reconstructs the fixed canonical COSE contract independently: minimal tag
18, definite four-item array, byte-string protected map, empty unprotected map,
null detached payload, 64-byte raw ECDSA signature, exact protected headers
`1=-7`, `4=UTF8(kid)`, `-70000=scope`, `-70001=nonce`,
`-70002=JCS-RFC8785`; and `Signature1` with empty external AAD and JCS of the
unsigned logical message. Nonminimal CBOR lengths, wrong headers, attached
payload, extra fields, indefinite arrays and trailing bytes reject. The decoder
is **fixed-contract**, not a general CBOR/COSE library. No Python, historical Node
signature-verification function, shell, network or external key service is called
by either Node audit interface.

## Profiles and limits

The byte parser/JCS profile uses scalar Unicode, UTF-16 key ordering and safe
integers; floats/exponent spellings, duplicate JSON keys, invalid UTF-8 and lone
surrogates reject. Unicode is not normalized. Equivalent JSON whitespace,
property ordering and escapes preserve logical signatures; exact wire hashes
still change and all archive references must be rebound accordingly.

Both Node cryptographic primitives have local 2 MiB message and depth-128 parser
caps. These are tool limits, not qualified network/runtime bounds. Primitive-only
tests cover long COSE protected-header length encodings; those oversized nonce
fixtures are not protocol-Schema-positive examples. Python's old COSE primitive
does not itself impose the same byte/depth caps or all envelope Schema types.
Therefore finite cross-runtime agreement is not universal primitive equivalence.
The join requires the pinned message Schema before either primitive is used.

Historical unused Base64url pad-bit aliases remain accepted in both JWS and COSE;
same decoded artifact bytes do **not** imply same exact message wire bytes. No
production acceptance-policy decision was made. The prior recommendation to
review canonical artifact spelling and D10/D11 byte-identity/cache implications
remains an owner-dependent branch, not silently adopted by these modules.

## Results must not be promoted

Successful joins set `signatureVerified`, `messageSignaturesVerified`,
`callerKeyBindingsMatched` and `nodeLocalAuditVerified`. The signature scope is
`ALL_REFERENCED_UNIQUE_MESSAGE_WIRES_ONLY`. Per-wire summaries identify the exact
binding and public-key SPKI DER digest; format counts identify JWS/COSE coverage.
Nested historical signature flags stay false. Optional external digest matches
bind to values supplied by the caller; they do not authenticate those values.

`offlineReplayVerified=false` deliberately distinguishes the Node audit from
Python v2's new-temporary-SQLite execution. `fullPythonAuditEquivalent=false`
remains explicit. Both runtimes agree on the tested acceptance cases and exact
per-wire crypto summaries; no full-input equivalence proof is claimed.

Trust roots, sender-key ownership, key validity/revocation, persistent nonce
admission, plan/trace/ledger authenticity, archive/capture/loss provenance,
independent resource/deadline verification, future loss bounds, permission to
apply effects, host qualification and full-protocol qualification all remain
false. Source-byte pins detect drift of expected files; they are not runtime
attestation or protection against a malicious process changing loaded modules.

## Verification and remaining work

See `signed-local-evidence-node-test-report-v1-20261006.json` for exact commands,
counts, source pins and preserved first-run failures. Tests use memory-only
ephemeral P-256 signers and local temporary SQLite fixtures, not experiments.
Coverage includes committed/rejected Unicode and ASCII archives, all four
successful phases, mixed formats, nonselected-wire tampering after coordinated
rehashing, caller-input/key negatives, signed-but-inconsistent ledger negatives,
dependency drift, Schema single-read controls and independent COSE primitives.

This closes the previous missing independent Node **all-message signature join**,
not all protocol evidence obligations. Next local work should compare combined
cross-runtime results and acceptance scopes against a single versioned
conformance/API index and identify uncovered cases. D1–D11, trusted key/nonce
admission, real D/Rmax and official cross-host qualification remain external
decision/evidence gates. Production Schema/enumerations, historical evidence and
the pending D7 registry identity chain have not been changed or approved.
