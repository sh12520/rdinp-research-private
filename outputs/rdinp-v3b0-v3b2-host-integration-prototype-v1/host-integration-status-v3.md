# V3-B0/v3b2 host integration candidate — status v3

Status: disposable local prototype only. It is not frozen, deployable, or
authorized for a formal/cross-host run. No remote host, server, formal package,
or previous experiment evidence was modified.

## Newly exposed integration defects

1. The cloned v3b0 host runner constructs `probeId` as
   `studyRunId + ":" + trialId`. The legal bounds are 40 and 32 ASCII
   characters, so the maximum is 73. The initial v3b2 candidate capped this
   field at 32; the candidate schema and fast validators now agree on 73.
2. With that maximum identity, the old 384-byte certificate chunk produces a
   1,039-byte maximum encoded response, above the 1,000-byte application
   payload ceiling. The candidate chunk is now 351 raw
   bytes (468 Base64 characters), with at most 187 chunks for a 65,536-byte
   certificate. The fully encoded maximum-field response was measured at 997
   bytes, leaving 3 bytes below the ceiling.
3. The host receive-loop adapter previously rejected every datagram over 1,000
   bytes before checking whether it was a registered v3b2 response. That
   incorrectly intercepted an unrelated legacy `B0_CONSUME_ACK`. It now first
   identifies registered v3b2 responses; the v3b2 collector enforces the
   ceiling for those responses, while unrelated legacy messages remain with
   the legacy receive path.

## Updated local capacity arithmetic

- Historical frozen v8 inventory: `12 * (27 + 171) + 3 * 2 = 2,382`.
- Current unfrozen candidate: `12 * (27 + 187) + 3 * 2 = 2,574` planned
  logical operations.
- Add one post-reassembly fail-closed ABORT collector: client registry limit
  `2,575`.
- A separate 4,000-entry server request-digest cap exceeds the conservative
  15-transfer maximum-size inventory `15 * (27 + 187 + 1) = 3,225`.

These revised chunk and inventory values are not preregistered in the v8 plan.
That plan, its hashes, and all old experiment evidence remain untouched. Any
future formal candidate needs a new plan, manifests, source hashes, and review.

## Restart/recovery boundary found during audit

The current clone does not resume a transfer after a process restart:

- `TransferLedger.transfers` and `nonce_bindings` are in-memory dictionaries;
- the host initializes `states` and its once-per-process issuance set empty;
- the issuer adapter creates a new transfer ledger and context map at startup;
- `HashLedger` appends and verifies hash chains but refuses an existing path and
  does not load/replay those records into protocol state.

Consequently, a restarted process cannot answer an identical COMMIT/GET from
restored state. Treat a process interruption as a failed/incomplete attempt;
preserve its partial evidence and use only a separately preregistered fresh
attempt with a new evidence directory. The cloned host loop checks the
attempt-ordinal range within one process but does not persist/reconcile that
ordinal across restarts; an outer coordinator or validator must prevent
exceeding the preregistered three attempts. No crash-recovery guarantee is
claimed. If crash recovery
is required for the eventual negotiation protocol, it needs a separately
designed durable atomic state machine, not just the existing append-only event
hash chain.

## Verification performed locally

- The cloned server/client main loops completed one synthetic, no-loss,
  one-observation run over direct `127.0.0.1` UDP.
- A 65,536-byte synthetic certificate split into all 187 chunks reassembled
  byte-for-byte; every maximum-identity chunk response validated under the
  1,000-byte ceiling, and the largest legal full chunk measured 997 bytes.
- Client and server summaries both reported valid; one candidate certificate
  was issued and one nonce burned. This is only a software smoke, not a timing,
  loss, PMTU, capture, cross-host, or qualification result.
- Latest full workstation suite: 29 tests passed, 0 failures.
- Python 3.11 compatibility check: 25 Python files compiled in memory and both
  JSON Schemas parsed successfully. This is a syntax/schema-JSON check only;
  the full suite was not run under Python 3.11.
- The actual host-runner smoke test is isolated in
  `test_host_candidate_runner_loopback.py`; it writes only to a temporary
  directory and changes no formal evidence.

## Still required before any formal run

1. Review the revised 73-character probe identity, 351-byte chunk format,
   187-chunk bound, and 2,575-operation client registry as one protocol change.
2. Create a new versioned plan and regenerate package manifests/hashes; do not
   reuse the frozen v8 plan or artifacts.
3. Re-run appropriate package tests in supported Windows/Linux environments,
   then separately review actual deadline, loss, PMTU, packet-capture, and
   privilege assumptions.
4. Obtain explicit authorization before deployment or any formal run.
