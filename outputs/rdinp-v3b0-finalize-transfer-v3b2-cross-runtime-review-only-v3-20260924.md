# v3b2 candidate v8 — cross-runtime review only; do not run a formal matrix

This bundle contains the Schema, canonical vectors, reference state machine, finite loss/deadline model, v8 preregistration, tests, and hash manifest. It intentionally contains no UDP host runner, relay, namespace setup, or privileged command.

Candidate v8 preserves the 65,536-byte certificate ceiling, accounts for all 171 possible chunks with a 1,000 ms maximum GET phase, derives exact transfer/capture counts from each accepted COMMIT_ACK chunk count, and sums probe packet/drop counters from the preregistered per-trial attempt vectors. It remains unfrozen and is not a formal-run package.

## Linux server: read-only review

Upload the archive to `/home/apple` using the normal file-transfer mechanism. Compare its SHA-256 with the sender-provided value. Extract only into a new directory that does not already exist; never overwrite a prior attempt. Then run:

```bash
cd /home/apple/rdinp-v3b2-cross-runtime-review-v3
python3 --version
python3 -B verify_rdinp_v3b2_canonical_runtime.py
python3 -B -m unittest -v \
  test_rdinp_v3b2_wire_vectors \
  test_rdinp_v3b0_finalize_transfer_v3b2_schema \
  test_rdinp_v3b2_finalize_transfer_reference \
  test_rdinp_v3b2_finalize_transfer_burst_deadline_model \
  test_rdinp_v3b2_preregistration_candidate
```

Expected server runtime is the previously reported Python 3.12.4. The verifier must report `valid: true`, 10 vectors checked, maximum payload 1,000 bytes, plan SHA-256 `a79e9d6dc736c3a4123b96b2e745b650f84d20447582dee0d7a6e90336c28f87`, schema SHA-256 `54610ea17d0d82ec97ebd8b497e247a8c8cba51289a856d0acc6723022be513f`, and wire-ledger SHA-256 `6ca3fde1e6ab190e939f43164682d11816ebe7b9f9e23dbe37d3a5f7a426471b`. The unit-test command must complete with zero failures. If `jsonschema` is unavailable, stop and report that; do not install packages or continue toward formal execution.

These commands do not open sockets, change network state, generate experimental evidence, or qualify a host. Do not run a matrix from this review-only bundle.

## Remaining gates

Passing these checks verifies offline parsing, canonical vectors, plan binding, formulas and tests on the server Python runtime only. It does not implement or qualify the actual Windows/server runners, and it does not measure delay, endpoint WCET, throughput, PMTU or relay fault placement. Those remain prerequisites for a separately reviewed frozen experiment package. Formal matrix execution is not authorized by this bundle.
