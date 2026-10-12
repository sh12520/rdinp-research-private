# RDINP V3-B0 continuation status v6

Date: 2026-09-24  
Status: local v3b2 transfer candidate review advanced; **unfrozen, not cross-host qualified, and no formal matrix authorized or run**.

## Current stage

The work is at self-contained implementation review. The v9 review bundle now includes the wire schema/vectors, state machine, loss/deadline/resource model, preregistration candidate, socketless endpoint/collector tests, and a localhost UDP integration smoke test. This closes the local software wiring gap, but not the Windows-client/Linux-server runner, target timing, path MTU, capture, or relay-fidelity gates.

## New local UDP integration result

- Test: `test_rdinp_v3b2_udp_loopback_integration.py`.
- Scope: binds only to `127.0.0.1`; deterministic in-process relay drops copy ordinals 1 and 2 for each request and response group and forwards ordinal 3.
- Flow: BEGIN + 25 SAMPLE + COMMIT + 171 CERTIFICATE_GET operations; 198 logical operations and 1,188 physical protocol datagrams offered across both directions.
- Checks: every logical response accepted, request/response payloads at most 1,000 bytes, all 65,536 certificate bytes reassembled and SHA-256 matched.
- Harness uses an eight-operation window to avoid overflowing localhost socket queues. Its 10-second per-window watchdog is test-only and is not protocol deadline evidence.
- Explicitly not tested: external network loss, Linux `netem`, PCAP/tcpdump, PMTU, WCET, throughput qualification, Windows/Linux cross-host behavior.

## Self-contained timing-model input

An isolated package replay exposed that the earlier deadline-model test depended on an attempt-3 client JSONL outside the v8 archive. v9 replaces that package-external dependency with `rdinp-v3b0-attempt3-trial-times-v1-20260924.json`, containing only three `trialId`/`trialElapsedNs` pairs and the source JSONL SHA-256 (`07756e846cea6064e056e1faa33897ff018442979ae77ade464c0b5ce88550f9`). The full client evidence was not copied into the review bundle.

## Verification

- v9 manifest: version 12, 26 artifact payloads; each payload size and SHA-256 matches.
- Canonical verifier: `valid=true`, 10 vectors, maximum payload 1,000 bytes; plan/schema/wire-ledger hashes unchanged.
- Full local Python 3.13.9 / `jsonschema` 4.25.0 suite: **70 passed, 0 failed across 9 modules**.
- Python 3.11.0 pure loss/deadline and preregistration tests: **16 passed, 0 failed**. Schema-dependent tests were not run there because `jsonschema` is absent; no dependency was installed.
- Canonical verifier on Python 3.14.4: valid; all ten vectors matched.
- Archive audit: 28 unique entries; all 26 manifest payloads plus review guide match; no `.pyc`/`__pycache__`; sidecar matches.

## v9 review bundle

- Archive: `rdinp-v3b0-finalize-transfer-v3b2-cross-runtime-review-only-20260924-v9.tar.gz`
- Size: 72,108 bytes
- SHA-256: `fd71ffdaa3f68c5ee6f5d9f7abd0c412ede1e131bab9377730d23dff0f7f669b`
- Entries: 28
- Sidecar: `rdinp-v3b0-finalize-transfer-v3b2-cross-runtime-review-only-20260924-v9.tar.gz.sha256`
- Review steps: [v9 cross-runtime review guide](rdinp-v3b0-finalize-transfer-v3b2-cross-runtime-review-only-v9-20260924.md)

## Next gates

1. Transfer the v9 archive and sidecar to the server using the user's normal SFTP workflow. Extract only into a new directory and follow the guide's read-only verifier plus nine-module test command. Do not install `jsonschema`; stop if unavailable or any check fails.
2. If server-side review passes, design and review actual Windows-client/Linux-server runners that use the same frozen schemas, endpoint, collector, and deadlines.
3. Independently establish target endpoint processing bounds, path-delay budget, effective PMTU for the 1,000-byte UDP payload plus headers/tunnel overhead, fragment-inclusive capture behavior, and relay loss scope/fidelity.
4. Only after these gates have evidence should the preregistration be frozen and a separately authorized coordinated cross-host matrix be considered.

## Remote status

The previous local SSH attempt failed authentication before any remote command. This turn did not upload the bundle, connect to the server, run a server command, use privilege, or start a formal experiment. The new UDP test ran only on localhost.
