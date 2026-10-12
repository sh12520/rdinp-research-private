# Cross-runtime review-only bundle — DO NOT RUN A FORMAL MATRIX

This bundle contains only the unfrozen v3b2 Schema, pure-Python reference model, finite offline model, wire vectors, preregistration candidate, local tests, and hash manifest. It intentionally contains no UDP host runner, no relay, no namespace setup, and no privileged command.

Purpose: verify that the candidate artifacts parse consistently on the Linux server runtime and compare its canonical JSON bytes/digests with the local Windows result before any implementation or formal experiment is considered.

## Linux server: read-only checks

After uploading the archive to `/home/apple`, first confirm the SHA-256 shown by the local sender, then extract only into a new directory that does not already exist. Do not overwrite an earlier attempt directory.

Inside the extracted folder, run:

```bash
python3 --version
python3 -B verify_rdinp_v3b2_canonical_runtime.py
python3 -B -m unittest -v \
  test_rdinp_v3b2_wire_vectors \
  test_rdinp_v3b0_finalize_transfer_v3b2_schema \
  test_rdinp_v3b2_finalize_transfer_reference \
  test_rdinp_v3b2_finalize_transfer_burst_deadline_model \
  test_rdinp_v3b2_preregistration_candidate
```

Expected runtime for this check is the server's previously reported Python 3.12.4. The canonical verifier must report `valid: true`, 10 vectors checked, maximum payload 1000, the v6 plan digest, and the same schema/ledger hashes as the manifest. The test command must complete with zero failures. If `jsonschema` is unavailable, stop and report that fact; do not install packages or continue to a formal run without authorization.

These checks do not open sockets, change network state, generate experimental evidence, or qualify the host. Do not run a matrix from this review-only bundle.

## Remaining gates after review

Even if these checks pass, the v3b2 package remains a candidate. The actual Windows client and Linux server runners must still implement and test the response allowlist, pipelined phase semantics, B=2 injection point, size gate, and terminal rules. Delay, endpoint WCET, throughput and PMTU must be measured or rejected before a separately frozen experiment package is created. Formal matrix execution is not authorized by this archive.

The current candidate manifest is `rdinp-v3b0-finalize-transfer-v3b2-candidate-manifest-v3-20260924.json`.
