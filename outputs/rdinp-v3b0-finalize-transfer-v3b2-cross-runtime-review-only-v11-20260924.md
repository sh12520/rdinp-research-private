# v3b2 candidate v11 plus localhost UDP integration smoke — cross-runtime review only

This review bundle contains the closed JSON Schema, ten canonical wire vectors, reference transfer ledger, finite loss/deadline model, v8 preregistration candidate, socketless server datagram adapter, socketless client logical-response collector, maximum-certificate simulations, and regression tests. It intentionally contains no cross-host UDP runner, namespace setup, or privileged command. The only socket test is bound to `127.0.0.1` and uses an in-process deterministic relay.

Candidate v11 preserves the 65,536-byte certificate ceiling, accounts for all 171 possible chunks with a 1,000 ms modeled GET phase, derives exact transfer/capture counts from each accepted COMMIT_ACK chunk count, and sums probe packet/drop counters from the preregistered per-trial attempt vectors. It remains unfrozen and is not a formal-run package.

The registered `B=2` consecutive-loss model guarantees at least one delivered datagram from each contiguous three-copy group, not all three. The client therefore completes a logical finalize-transfer operation on its first valid, identity-matching ACK copy; it does not wait for all physical ACK copies. A batch completes only after one acceptable ACK per expected logical operation. The one-group/no-application-resend rule applies to finalize-transfer operations; the separately preregistered clock-probe attempt sequence is unchanged. See `rdinp-v3b0-finalize-transfer-v3b2-copy-delivery-semantics-clarification-v2-20260924.md` for the normative boundary.

Draft v4 corrects a normative wording mismatch in draft v3: idempotent ledger behavior is not the same as an ACK retransmission policy. For one triplicate request group, the endpoint dispatches the first accepted copy once and emits one three-copy ACK group; subsequent physical copies with the same semantic digest are suppressed without another ACK group. The client completes on the first matching ACK. No retry-budget or preregistered count changed.

The response collector uses a fast exact-shape validator on each packet; the full Draft 2020-12 schema is checked at startup and serves as the test oracle. The differential test compares both decisions across valid branches and more than 200 boundary mutations. COMMIT_ACK does not echo transcript/count fields; exactly one COMMIT is permitted per transfer identity.

The socketless full-flow test exercises the maximum 65,536-byte certificate (171 chunks) while legal request/response burst losses leave only one response copy per operation delivered. It asserts 1,188 transfer datagrams and verifies byte-for-byte reassembly. Its latest local Python 3.13.9 test execution took about 0.44 s, including all socketless model work; this is a development smoke timing, not a WCET or target-host qualification.

The conditional deadline model uses a bundled three-row projection of the preserved v2 attempt-3 `trialId` and `trialElapsedNs` values. The source JSONL SHA-256 is recorded in that projection (`07756e846cea6064e056e1faa33897ff018442979ae77ade464c0b5ce88550f9`). The full client evidence is not copied into this review bundle; the exact input needed by the model is included, so the nine-module suite is self-contained apart from the declared `jsonschema` dependency.

The added UDP loopback integration test exercises BEGIN + 25 SAMPLE + COMMIT + 171 GET logical operations through real localhost UDP sockets. A deterministic in-process relay discards request/response copy ordinals 1 and 2, forwarding ordinal 3 in each three-copy group. It verifies 1,188 offered protocol datagrams, the 1,000-byte application-payload ceiling, all 198 logical responses, and SHA-256-valid reassembly of the 65,536-byte certificate. Every phase is submitted under one local watchdog; the client drains available ACKs nonblocking after each eight logical sends without waiting for them or resetting the phase deadline. The smoke requests 2 MiB send/receive buffers on its local sockets (the OS may cap the effective value). The 10-second watchdog and socket settings are harness controls, not protocol timing evidence. This does not test a physical network, kernel/netem loss, PCAP/tcpdump, path MTU, host WCET, or cross-host behavior.

The complete local Python 3.13.9 / jsonschema 4.25.0 run has 70 passing tests in nine modules. This verifies implementation wiring only; it does not make a performance or network qualification claim.

## Linux server: read-only review

Transfer this archive to `/home/apple` using the usual file-transfer mechanism. Verify the SHA-256 against the sender-provided sidecar. Extract only into a new directory that does not already exist; do not overwrite a prior attempt. Then run:

```bash
cd /home/apple/rdinp-v3b2-cross-runtime-review-v11
python3 --version
python3 -B verify_rdinp_v3b2_canonical_runtime.py
python3 -B -m unittest -v \
  test_rdinp_v3b2_wire_vectors \
  test_rdinp_v3b0_finalize_transfer_v3b2_schema \
  test_rdinp_v3b2_finalize_transfer_reference \
  test_rdinp_v3b2_finalize_transfer_burst_deadline_model \
  test_rdinp_v3b2_preregistration_candidate \
  test_rdinp_v3b2_datagram_endpoint \
  test_rdinp_v3b2_response_collector \
  test_rdinp_v3b2_socketless_burst_flow \
  test_rdinp_v3b2_udp_loopback_integration
```

Expected server runtime is the previously reported Python 3.12.4. The verifier must report `valid: true`, 10 vectors checked, maximum payload 1,000 bytes, plan SHA-256 `a79e9d6dc736c3a4123b96b2e745b650f84d20447582dee0d7a6e90336c28f87`, schema SHA-256 `54610ea17d0d82ec97ebd8b497e247a8c8cba51289a856d0acc6723022be513f`, and wire-ledger SHA-256 `6ca3fde1e6ab190e939f43164682d11816ebe7b9f9e23dbe37d3a5f7a426471b`. All nine test modules must complete with zero failures. The endpoint, collector, and localhost integration tests need an installed `jsonschema` version that supports Draft 2020-12. If unavailable, stop and report it; do not install packages or continue toward formal execution.

The verifier and first eight modules do not open sockets. The ninth test opens UDP sockets only on `127.0.0.1` for a local smoke test and closes them during teardown. These commands do not change network configuration, generate formal experimental evidence, or qualify a host. Do not run a matrix from this review-only bundle.

## Remaining gates

Passing these checks verifies parsing, canonical vectors, plan binding, formulas, endpoint/collector behavior, a localhost socket path, and tests on the server Python runtime. It does not implement or qualify actual Windows/server runners, and it does not measure target delay, endpoint WCET, throughput, PMTU, capture completeness, or relay fault placement. Those remain prerequisites for a separately reviewed frozen experiment package. Formal matrix execution is not authorized by this bundle.
