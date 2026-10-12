# v3b2 candidate v7 — cross-runtime review only; do not run a formal matrix

This package is a static candidate-review bundle. It contains the closed Schema, canonical vectors, reference state machine, finite loss/deadline model, v7 preregistration, tests and hashes. It intentionally contains no UDP host runner, relay, namespace setup or privileged command.

The previous review bundle v1 describes candidate v6. Use this v2 bundle for the certificate-size/deadline correction: it preserves the 65,536-byte ceiling, budgets up to 171 chunks, uses a 1,000 ms maximum-certificate GET phase, and defines per-trial packet/capture formulas from the accepted COMMIT_ACK chunk count. It remains unfrozen and is not a formal-run package.

## Linux server read-only review

Upload the archive to `/home/apple` through the existing file-transfer mechanism. First compare its SHA-256 with the value supplied by the sender. Extract only into a new, empty review directory; do not overwrite any previous attempt. Then run:

```bash
cd /home/apple/rdinp-v3b2-cross-runtime-review-v2
python3 --version
python3 -B verify_rdinp_v3b2_canonical_runtime.py
python3 -B -m unittest -v \
  test_rdinp_v3b2_wire_vectors \
  test_rdinp_v3b0_finalize_transfer_v3b2_schema \
  test_rdinp_v3b2_finalize_transfer_reference \
  test_rdinp_v3b2_finalize_transfer_burst_deadline_model \
  test_rdinp_v3b2_preregistration_candidate
```

Expected server interpreter is the previously reported Python 3.12.4. The verifier must report `valid: true`, 10 vectors, maximum payload 1,000 bytes, v7 plan digest `b2019518ffef9bd02e04e954de32f7bce43aa38ad7e2bddb71fbf71b402b6088`, schema digest `54610ea17d0d82ec97ebd8b497e247a8c8cba51289a856d0acc6723022be513f`, and ledger digest `6ca3fde1e6ab190e939f43164682d11816ebe7b9f9e23dbe37d3a5f7a426471b`. The complete test suite should finish with zero failures. If `jsonschema` is unavailable, stop and report it; do not install packages or proceed toward any formal run.

These commands do not open sockets, change network state, generate experimental evidence, or qualify a host. Do not run a matrix from this review-only bundle.

## Gates after review

Passing these static checks only verifies parsing, canonical bytes, plan binding and offline tests on the server interpreter. It does not implement the actual Windows/Linux runners or measure delay, endpoint WCET, throughput, PMTU or relay fault placement. Those gates remain prerequisites to a separately reviewed frozen experiment package. Formal matrix execution is not authorized by this bundle.
