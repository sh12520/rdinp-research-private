# v3b2 candidate v8 plus datagram adapter — cross-runtime review only

This offline review bundle contains the closed JSON Schema, ten canonical wire vectors, reference transfer ledger, finite loss/deadline model, v8 preregistration candidate, socketless datagram adapter, and regression tests. It intentionally contains no UDP host runner, relay, namespace setup, or privileged command.

Candidate v8 preserves the 65,536-byte certificate ceiling, accounts for all 171 possible chunks with a 1,000 ms maximum GET phase, derives exact transfer/capture counts from each accepted COMMIT_ACK chunk count, and sums probe packet/drop counters from the preregistered per-trial attempt vectors. It remains unfrozen and is not a formal-run package.

The adapter consumes one datagram payload and returns either a fail-closed drop/suppression or one contiguous group of three response payloads. Under the registered `B=2` consecutive-loss model, the receiver is guaranteed at least one copy from a length-three group—not all three. The client collector therefore completes a logical operation on its first valid, identity-matching response copy; a batch completes only after one acceptable ACK per expected logical operation. Do not wait for all three physical ACK copies. See `rdinp-v3b0-finalize-transfer-v3b2-copy-delivery-semantics-clarification-v1-20260924.md` for the normative clarification and its no-application-resend rule.

## Linux server: read-only review

Transfer this archive to `/home/apple` using the usual file-transfer mechanism. Verify the SHA-256 against the sender-provided sidecar. Extract only into a new directory that does not already exist; do not overwrite a prior attempt. Then run:

```bash
cd /home/apple/rdinp-v3b2-cross-runtime-review-v5
python3 --version
python3 -B verify_rdinp_v3b2_canonical_runtime.py
python3 -B -m unittest -v \
  test_rdinp_v3b2_wire_vectors \
  test_rdinp_v3b0_finalize_transfer_v3b2_schema \
  test_rdinp_v3b2_finalize_transfer_reference \
  test_rdinp_v3b2_finalize_transfer_burst_deadline_model \
  test_rdinp_v3b2_preregistration_candidate \
  test_rdinp_v3b2_datagram_endpoint
```

Expected server runtime is the previously reported Python 3.12.4. The verifier must report `valid: true`, 10 vectors checked, maximum payload 1,000 bytes, plan SHA-256 `a79e9d6dc736c3a4123b96b2e745b650f84d20447582dee0d7a6e90336c28f87`, schema SHA-256 `54610ea17d0d82ec97ebd8b497e247a8c8cba51289a856d0acc6723022be513f`, and wire-ledger SHA-256 `6ca3fde1e6ab190e939f43164682d11816ebe7b9f9e23dbe37d3a5f7a426471b`. All six test modules must complete with zero failures. The endpoint test needs an installed `jsonschema` version that supports Draft 2020-12. If unavailable, stop and report it; do not install packages or continue toward formal execution.

These commands do not open sockets, change network state, generate experimental evidence, or qualify a host. Do not run a matrix from this review-only bundle.

## Remaining gates

Passing these checks only verifies offline parsing, canonical vectors, plan binding, formulas, and tests on the server Python runtime. It does not implement or qualify actual Windows/server runners, and it does not measure target delay, endpoint WCET, throughput, PMTU, capture completeness, or relay fault placement. Those remain prerequisites for a separately reviewed frozen experiment package. Formal matrix execution is not authorized by this bundle.
