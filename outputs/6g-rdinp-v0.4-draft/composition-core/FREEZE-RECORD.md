# RDINP V0.4 composition-core candidate freeze record

Date: 2026-09-20

Status: **core candidate frozen and root-registry integrated; cross-host validation pending**.

## Frozen decisions

1. The first study stage excludes dynamic agent discovery.
2. The fault model is bounded consecutive directional loss, bounded delay,
   bounded local dispatch jitter, bounded processing and explicit clock model.
3. `maxAttempts = B + 1`; exceeding the observation bound terminates as
   `ASSUMPTION_BOUND_EXCEEDED`, not as a resource rejection.
4. Resource acceptance is two-step: signed offer/reservation, followed by an
   exactly bound commit and durable receipt.
5. Unknown post-commit effect terminates as `RECOVERY_REQUIRED`; the initiator
   cannot infer rollback or reallocate a conflicting resource.
6. Every wire message is Profile-pinned, idempotency-keyed and signed over RFC
   8785 JCS input. The constrained-UDP Profile pins detached COSE_Sign1 so the
   complete signed JSON remains within one 1400-byte datagram; detached JWS is
   retained for the HTTP binding and requires its own size admission.
7. A2A carries the RDINP object as an extension data Part. A2A Task state is a
   lifecycle projection and cannot replace the RDINP resource state machine.

## Evidence admitted for this freeze

- Day60 formal kernel matrix: 72/72 valid trials.
- Packet oracle: 648 expected and 648 observed records.
- Fault oracle: 108 expected and 108 observed drops.
- Terminal distribution: 18 committed, 18 rejected, 36 assumption-bound
  exceeded.
- Capture loss: zero.
- Evidence-tree SHA-256:
  `101f1d506426db75645b1288617eb8917d179953cd8cdd2afcee89dd667b70ce`.

These results validate the mechanism on the frozen single-host Linux namespace
topology and Profile. They do not establish a population-level performance
claim or a cross-host bounded-clock claim.

## Gates before V0.4 release candidate

- **Completed:** integrate the composition artifacts into the root protocol
  registry without renumbering or weakening existing message/error semantics.
- Run a cross-host experiment for `BOUNDED_OFFSET` with measured clock-error
  evidence and delayed/reordered commit receipts.
- **Completed:** add signature verification vectors for every composition
  message and terminal-record example; the result pins COSE_Sign1 to the
  1400-byte UDP Profile and retains JWS for HTTP.
- **Completed for the frozen adapter surface:** independent Python and Node.js
  implementations agree on all four OpenAPI/A2A terminal mappings. A full
  independent network-stack execution remains future external validation.
- Review the normative language and assign stable, non-draft URIs only after
  those gates pass.
