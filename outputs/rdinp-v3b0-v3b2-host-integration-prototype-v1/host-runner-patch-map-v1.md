# V3-B0 → v3b2 host-runner patch map v1

Status: implementation map based on read-only inspection of the existing
attempt-3 package and local-only adapter prototype. This is not a patch to the
attempt-3 package, not a frozen build, and not authorization to run hosts.

Historical profile note: the v8 figures in this map assume 384-byte chunks and
the 2,382-operation inventory. The current unfrozen prototype supersedes those
values with a 351-byte chunk, 187-chunk maximum, and 2,575-operation client
registry after the maximum-identity wire-size defect was found. See
`host-integration-status-v3.md`; do not use the v8 package or this map's old
numeric bounds for a formal run.

## Server insertion points

Source reviewed:
`outputs/rdinp-v3b0-clock-qualification-v2-attempt3/common/clock_server.py`

1. After loading/validating the frozen plan and reading `server_boot_id`,
   construct one `V3B2LegacyServerBridge` using the plan, `SERVER_ID`, current
   server boot ID, fixed 5,000,000,000 ns lease, 15 retained transfers, and
   4,000 request-digest entries. Defaults match the candidate v3b2 plan.
2. Immediately after JSON decoding—and **before** the current protocol/version
   rejection at the top of the receive loop—call
   `bridge.dispatch(payload, message, peer, sock, record, monotonic_ns())`. If
   it returns a result, the bridge emits the exact three ACK payloads and
   records request/response/disposition identities; then continue. If it
   returns `None`, preserve the legacy handler unchanged.
3. When the existing `B0_CERT_START` branch first constructs `state`, add its
   register that same mutable state object with
   `bridge.register_probe_context(run_id, trial_id, state)`; the bridge writes
   and collision-checks the run/trial identity keys because the old state does
   not carry both IDs. Its `probeResponses` dict is filled
   by the unchanged legacy probe handler; the issuer uses those exact stored
   request/response hashes and server timestamps at COMMIT.
4. The transfer callback updates `state["certificate"]` and
   `state["certificateSha256"]` only after a semantically valid COMMIT, so the
   existing consume/lifecycle/trial-finish path can remain on legacy
   `PROTOCOL`/`VERSION` messages.
5. Remove or explicitly reject legacy `B0_FINALIZE_REQUEST` in the new package;
   otherwise the old oversized issuance path remains reachable alongside the
   new protocol. Keep the attempt-3 source/evidence untouched and make this a
   separately named version.

`rdinp_v3b2_server_bridge.py` plus the localhost server test cover probe-state
registration, routing, contiguous three-ACK emission, and per-datagram evidence
events. The bridge is exercised by the prototype's local socket server, but it
does not yet patch or execute the real Linux server loop.

## Client replacement boundary

Source reviewed:
`outputs/rdinp-v3b0-clock-qualification-v2-attempt3/common/clock_client.py`

Keep unchanged: `B0_CERT_START`, the bounded nine-attempt probe loop, the exact
sample objects, four candidate lifecycle observations, `B0_TRIAL_FINISH`, and
`B0_MATRIX_FINISH`.

Replace only the single `B0_FINALIZE_REQUEST`/`B0_FINALIZE_ACK` block with the
`V3B2FinalizeClient.finalize(...)` call. Initialize one
`BoundedUdpPhaseClient` on the legacy socket for the whole matrix and, inside
the legacy `receive_matching` loop, call
`route_background_datagram(payload, peer, phase)` before classifying a packet
as stale. This consumes later equivalent v3b2 ACK copies while preserving the
legacy lifecycle control channel. The orchestrator then:

1. Create a fresh 128-bit `transferId`; compute the canonical sample transcript
   digest; bind the BEGIN to the same run/trial/probe, challenge nonce, client
   boot ID, client issuance wall/monotonic anchors, and exact count of 25.
2. Send BEGIN as one contiguous copy group using one absolute 800 ms deadline.
3. Send the 25 SAMPLE requests, in sequence order, as one pipeline under one
   absolute 800 ms deadline; do not stop-and-wait each sample.
4. Send COMMIT under its own absolute 800 ms deadline. Use only the accepted,
   transfer-identity-bound ACK to learn the certificate SHA and chunk count.
5. Request chunk indexes `0..C-1` in order as one batch under one absolute
   1,000 ms deadline. Reassemble exact bytes by index; verify byte length,
   SHA-256, canonical UTF-8 JSON, certificate digest, candidate flags, plan
   digests, sample transcript digest, and the existing evidence digest before
   writing a candidate or sending any lifecycle observation.
6. Fix one five-second transfer lease deadline before BEGIN. Each of the four
   phase deadlines and the one 800 ms ABORT deadline is capped by that same
   absolute lease and the enclosing trial deadline. A missed deadline does not
   start a second application-level send group.
   Follow the preregistered bounded ABORT/fail-closed branch. Do not claim a
   shared terminal if the abort ACK is absent or reports `COMMITTED_TOO_LATE`.

The current local `V3B2FinalizeClient` prototype implements these five phases,
certificate reconstruction/evidence-digest checks, and a five-second lease
deadline fixed before BEGIN. The exact 15-trial v8 registry capacity is
`12 * (27 + 171) + 3 * 2 = 2,382`: twelve successful transfers at maximum chunk
count, plus three planned BEGIN→ABORT cases. This is a candidate implementation
and still needs evidence fields, client-matrix integration, and host review.

`BoundedUdpPhaseClient` is a candidate implementation of triplicate sending,
one-of-three response acceptance, late duplicate routing, conflict rejection,
one-time schema-validator loading, configured-peer source binding, and a
2,382-operation memory cap. The host adapter must call
`route_background_datagram(payload, peer, phase)` in the legacy client's common
receive loop before recording an unrelated/stale response. This is necessary
after a v3b2 phase returns on its first valid ACK while later equivalent ACK
copies may still be queued. It has only been tested against localhost sockets
and is not a host runner.

## Required package and instrument changes

- New package version and study-run IDs; all affected plan/build/manifests must
  be recomputed after source is final. Existing v3b0 build hashes do not bind
  these new modules and cannot be reused.
- Extend server/client hash-ledger events with `transferId`, phase, logical
  operation count, each physical copy ordinal, response copy ordinal, chunk
  index/count, phase start/end monotonic values, collector result, abort result,
  and raw application payload hashes/lengths.
- Relay applies the registered B=2 placements to each v3b2 logical group in
  the prescribed finalize scope; it must not add a second client-side retry.
- Capture parser validates the v3b2 request/ACK datagram multiset, variable
  `C_i`, exact PCAP formulas, fragment/truncation rejection, and tcpdump
  `captured=received`, `dropped=0`.
- Record effective socket receive/send buffers and observable queue/drop
  counters. Requested `SO_RCVBUF`/`SO_SNDBUF` values alone are insufficient.
- Run schema differential tests and all v3b2 tests on Windows Python 3.13 and
  Linux Python 3.12.4. Do not install dependencies as part of a run gate.
- Before freezing: read-only host readiness, supported PMTU at least 1,048
  bytes, capture BPF including non-initial IPv4 fragments, service/port gate,
  process/capture ownership, and bounded termination must pass.

## Current gate result

Local server-bridge/adapter/phase/router/finalize-client prototype: 13/13 tests pass on workstation Python
3.13.9. Existing Windows/Linux host runners remain unchanged. Linux v3b2
cross-runtime tests have not been run in this prototype, the router has not
been inserted into the server, and the old Windows client has not yet been
converted. Formal matrix remains blocked; no remote command was issued.
