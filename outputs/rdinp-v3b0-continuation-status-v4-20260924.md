# RDINP V3-B0 continuation status v4

Date: 2026-09-24  
Status: local protocol candidate plus socketless adapter; **not frozen, not host-qualified, no formal matrix authorized or run**.

## Current phase

The work remains at cross-runtime and target-host review—not at formal experimentation. Candidate v8 fixes the V3-B0 finalize-transfer message shapes, finite B=2 loss/deadline model, preregistered trial inventory, chunk-dependent capture counts, and aggregate probe counters. A new socketless datagram adapter now exercises how validated wire payloads enter the reference ledger and how duplicate physical copies map to ACK groups. The actual Windows and Linux runners are still absent.

## Verified locally

- Candidate v8 plan SHA-256: `a79e9d6dc736c3a4123b96b2e745b650f84d20447582dee0d7a6e90336c28f87`.
- Canonical verifier: `valid: true`, 10 vectors checked, maximum payload 1,000 bytes, with identical schema/plan/vector digests on Python 3.11.0, 3.13.9, and 3.14.4.
- Eight unittest modules on local Python 3.13.9 with `jsonschema` 4.25.0: 68 passed, 0 failed. This includes the socketless endpoint and client response collector, fast-validator differential boundary corpus, all seven legal three-copy response-loss words for `B=2`, and a maximum-certificate end-to-end flow simulation.
- Loss-model audit found and corrected a wording ambiguity: `B=2` guarantees at least one delivery from each three-copy group, not all three. The endpoint contract and a normative clarification now require only one valid identity-matching response copy per logical operation; no second application resend group is permitted in this candidate profile. The full 59-test suite was rerun after this correction and passed.
- Full-flow integration caught and corrected a correlation mismatch: `COMMIT_ACK` does not echo the count/transcript digest, so the collector correlates it by the unique COMMIT-per-transfer rule rather than a nonexistent echoed field. The max-size transfer simulation now passes under legal request/response losses.
- Host-evidence schema/semantic crosscheck v10: 15/15 synthetic cases pass. This does not constitute live capture or PID evidence.
- Synthetic fragment-filter PCAP builder self-test: seven SLL records structurally checked. This did not invoke tcpdump or test the target Linux installation.
- Local adapter benchmark: 25 unique sample requests processed in about 13.2 ms total in one Python 3.13.9 run. This is not a WCET or target-host qualification.
- New socketless adapter contract and v4 review guide describe the bounded datagram interface and unresolved integration conditions.
- Current v7 review-only bundle contains 26 archive entries (24 manifested payloads, the review guide, and manifest v10): 64,645 bytes; SHA-256 `eb9c2171494cf7e9aad522fea2a254b18eebbe65cc488820126c2fd3d6b66e75`. The detached `.sha256` sidecar matches, and all 25 manifested payloads were checked inside the archive. Earlier v4–v6 bundles remain preserved but are superseded by the response collector and full-flow test. The current package is local-only and intentionally does not include host runners.

## What remains unverified

- Server-side Python 3.12.4 canonical verification and all six test modules.
- Availability/version of the server's `jsonschema` dependency; no dependency installation is authorized in the review sequence.
- Target Linux tcpdump/libpcap compilation and matching of the fragment-inclusive filter against the synthetic SLL fixture.
- Actual Windows-client/Linux-server runner integration, socket deadlines, capture lifecycle/argv/PID evidence, contiguous ACK transmission, and fail-closed handling.
- Target server processing-time distribution and a defensible WCET bound; effective PMTU at least 1,048 bytes for a 1,000-byte UDP application payload plus protocol overhead.
- Relay fault-placement/scope validation, formal preregistration freeze, cross-host matrix, and qualification report.

## Remote access and authorization

A read-only SSH probe returned `Permission denied (publickey,password)` before any remote command ran. No v4 review archive was uploaded and no server file was created. No privileged command, network setup, formal matrix, or evidence collection was performed.

## Next steps

1. Transfer the v7 review-only archive to the server and run only its listed read-only verifier and eight unittest modules as the ordinary user. Preserve prior attempt directories.
2. Separately test the proposed fragment-inclusive capture filter against the synthetic PCAP using the server's installed tcpdump/libpcap; do not run a formal trial.
3. Use review findings to implement actual Windows/Linux runners and repeat cross-platform tests.
4. Measure target resource and path assumptions (WCET, PMTU, delay, relay scope); reject or revise the plan if any bound is unsupported.
5. Freeze the preregistration only after the review gates pass. Coordinate and explicitly authorize the cross-host matrix separately.
