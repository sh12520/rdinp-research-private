# Day 25 — real JCS/JWS/COSE security profile

This directory replaces the measurement path's development placeholder with real asymmetric signatures:

- RFC 8785 JCS over the complete logical message with `signature` omitted;
- detached JWS Compact with ES256 or fully specified Ed25519;
- tagged, detached COSE_Sign1 with ES256 or fully specified Ed25519;
- protected binding of algorithm, key ID, JCS identifier, RDINP scope and nonce;
- tamper, property-order, scope, nonce and algorithm-confusion tests;
- public verification vectors and a 3,600-row processing/wire benchmark.

`OFFER_EVIDENCE_16K` is a benchmark-only size-stress object and is deliberately not claimed to satisfy the current OFFER Schema. PROFILE_UPDATE and OFFER use generated valid V0.4 objects.

The benchmark reports host-observed distributions. P95, P99 and maximum measurements are not deterministic WCET guarantees and cannot be inserted into a `LOWER_LAYER_DETERMINISTIC` Profile without a certified execution-time contract.

Run:

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\security\Test-SecurityBenchmark.ps1'
```
