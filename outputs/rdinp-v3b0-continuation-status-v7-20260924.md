# RDINP V3-B0 continuation status v7

Date: 2026-09-24  
Status: v3b2 candidate is at self-contained implementation review; **unfrozen, not cross-host qualified, and no formal matrix authorized or run**.

## Current stage

The v3b2 candidate now has a closed schema and canonical vectors, transfer state machine, B=2 burst-loss and conditional deadline/resource model, preregistration candidate, socketless server endpoint/client response collector, a maximum-certificate simulation, and a real-socket localhost integration smoke test. A documentation audit also corrected an ACK-replay ambiguity before freeze. None of this demonstrates cross-host timing, PMTU, packet capture fidelity, or kernel/network-loss behavior.

## Protocol clarification incorporated in draft v4

The prior draft v3 incorrectly said identical wire replays reuse cached replies. That wording conflicted with the adapter and tests, which suppress subsequent physical copies and do not send another ACK group. Draft v4 now distinguishes the layers:

- The client sends one contiguous three-datagram group per finalize-transfer logical operation.
- The first valid copy received is dispatched once and emits one three-datagram ACK group.
- Later copies with the same semantic digest are suppressed; they do not cause a second dispatch or ACK group.
- The client completes on its first valid identity-matching ACK; it does not wait for three copies.
- A later application-level resend group for the same finalize operation is not allowed in this profile. The separately preregistered clock-probe attempt sequence is unchanged.

This is a wording/contract correction only; no message fields, retry counts, plan identities, or aggregate formulas changed. The v2 clarification note records the exact wire behavior.

## Local UDP integration result

- Test: `test_rdinp_v3b2_udp_loopback_integration.py`; binds only to `127.0.0.1`.
- A deterministic in-process relay drops request and response copy ordinals 1 and 2, forwarding ordinal 3 for each logical operation.
- One full transfer covers BEGIN + 25 SAMPLE + COMMIT + 171 CERTIFICATE_GET operations: 198 logical operations and 1,188 client/server physical protocol datagrams offered.
- All 198 logical responses were accepted; every application datagram was at most 1,000 bytes; all 65,536 certificate bytes were reassembled with matching SHA-256.
- Eight logical operations per harness window bounds local socket queues. The 10-second watchdog is test-only, not a protocol deadline.
- No remote host, external interface, kernel/netem, tcpdump/PCAP, or timing qualification was used.

## Reproducible timing-model input

An isolated v9 package test exposed a package-external dependency on the old attempt-3 client JSONL. The model now reads `rdinp-v3b0-attempt3-trial-times-v1-20260924.json`, a minimal three-row projection containing only `trialId` and `trialElapsedNs`; it records source JSONL SHA-256 `07756e846cea6064e056e1faa33897ff018442979ae77ade464c0b5ce88550f9`. Full client evidence is not bundled.

## Verification

- Candidate manifest version 13: 26 payloads, all exact byte counts and SHA-256 values pass.
- Canonical verifier on Python 3.13.9 and 3.14.4: `valid=true`, 10 vectors checked, max payload 1,000 bytes; plan/schema/wire-ledger hashes match.
- Full nine-module suite on Python 3.13.9 / `jsonschema` 4.25.0: **70 passed, 0 failed**.
- Pure loss/deadline + preregistration subset on Python 3.11.0: **16 passed, 0 failed**. Schema-dependent tests were not run on 3.11 because `jsonschema` is not installed; no package was installed.
- Clean extracted staging directory rerun: canonical verifier and all 70 tests passed.
- Final archive audit: 28 unique entries; exact manifest inventory; every artifact and review guide hash valid; no Python cache files; sidecar matches.

## Current review-only bundle

- Archive: `rdinp-v3b0-finalize-transfer-v3b2-cross-runtime-review-only-20260924-v10.tar.gz`
- Size: 72,517 bytes
- SHA-256: `3675e40f068c6d811d03ccf62c891e77a1c594fd309aaa88a4088d792bd00a26`
- Entries: 28
- Sidecar: `rdinp-v3b0-finalize-transfer-v3b2-cross-runtime-review-only-20260924-v10.tar.gz.sha256`
- Documents: [review guide](rdinp-v3b0-finalize-transfer-v3b2-cross-runtime-review-only-v10-20260924.md), [candidate protocol draft v4](rdinp-v3b0-finalize-transfer-v3b2-draft-v4-20260924.md), [copy-delivery note v2](rdinp-v3b0-finalize-transfer-v3b2-copy-delivery-semantics-clarification-v2-20260924.md).

## Next gates

1. Transfer v10 plus sidecar to the server using the user's normal SFTP workflow. Extract only into a new directory and run the guide's read-only canonical verifier and nine-module tests as the ordinary user. Stop if Python/schema dependency or any test fails; do not install packages.
2. Implement and separately review real Windows client/Linux server runners around the endpoint, collector, absolute deadlines, send ordering, output gates, process lifecycle and capture evidence.
3. Measure actual endpoint processing bounds, path-delay budget, effective PMTU with tunnel overhead, target fragment-inclusive tcpdump/libpcap behavior, and relay loss scope/fidelity.
4. Freeze the preregistration only after those assumptions are supported, then consider a separately coordinated and authorized cross-host matrix.

Runner handoff checklist: [v3b2 host-runner implementation gates v1](rdinp-v3b0-host-runner-implementation-gates-v1-20260924.md). This is a design aid only; host runners are still not implemented.

## Remote status

The prior SSH attempt failed authentication before any remote command. This turn did not upload v10, issue any server command, use privilege, or start an experiment. The only UDP activity was the local `127.0.0.1` smoke test.
