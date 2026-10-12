# Day 25 strict analysis report

## Locked questions

1. What measured processing and wire cost does real JCS plus detached JWS/COSE add?
2. Which serialization/algorithm combinations should V0.4 retain?
3. Can empirical host timing be used as a deterministic protocol bound?

## Evidence inventory

- 4 security profiles × 3 message classes × 300 samples = 3,600 benchmark rows.
- Each timing sample is the mean of 20 inner operations after 400 warm-up sign/verify pairs per profile.
- All 3,600 measured verifications succeeded; tamper, scope, nonce and algorithm-confusion negatives are covered separately.
- PROFILE_UPDATE and OFFER are schema-valid V0.4 vectors; OFFER_EVIDENCE_16K is a benchmark-only size stress vector.
- Measurements describe this Windows/Node/OpenSSL host; they are not WCET certificates.

## OFFER focal summary

| Profile | JCS payload bytes | Detached artifact bytes | Signed JSON bytes | Sign path mean / P99 | Verify path mean / P99 | Two-endpoint mean / P99 | 320 ms budget mean / P99 |
|---|---:|---:|---:|---:|---:|---:|---:|
| JWS-ES256 | 1354 | 412 | 1976 | 0.2799 / 0.5780 ms | 0.3656 / 0.8584 ms | 0.6454 / 1.2980 ms | 0.2017% / 0.4056% |
| JWS-Ed25519 | 1354 | 417 | 1986 | 0.1656 / 0.3634 ms | 0.3066 / 0.6672 ms | 0.4722 / 0.9861 ms | 0.1476% / 0.3082% |
| COSE-ES256 | 1354 | 184 | 1809 | 0.2993 / 0.5971 ms | 0.3591 / 0.6878 ms | 0.6584 / 1.2528 ms | 0.2057% / 0.3915% |
| COSE-Ed25519 | 1354 | 186 | 1815 | 0.1780 / 0.3913 ms | 0.2950 / 0.6792 ms | 0.4730 / 0.9554 ms | 0.1478% / 0.2986% |

## Findings

Detached COSE_Sign1 is materially smaller than detached JWS because its protected header and structure use deterministic CBOR. When embedded back into the existing JSON signature field, base64url reduces but does not remove that advantage.

The 16 KiB stress vector makes canonicalization a larger share of the path, while the cryptographic artifact stays nearly constant except for protected-metadata length. Therefore Profile processing bounds must be conditioned on a declared maximum canonical message size, not only on the selected signature algorithm.

Observed P99 and maxima are empirical diagnostics. They cannot replace deterministic sender/receiver WCET contracts; V0.4 must add certified pre-send and receive-processing bounds or reject deterministic admission when such evidence is absent.

## Decision

Retain ES256 as the mandatory interoperability profile. Add fully specified Ed25519 as an optional profile and deprecate new use of the polymorphic `EdDSA` identifier. Permit detached COSE_Sign1 for constrained wireless bindings, while detached JWS remains the JSON/HTTP compatibility binding. Bind format, algorithm, key ID, scope, nonce and canonicalization inside the protected signature structure.

## Limitations

- Single host, process and crypto provider; no ARM/UE/edge hardware or HSM.
- Timing distributions include operating-system scheduling noise and are not worst-case execution-time proofs.
- The 16 KiB vector is intentionally outside the current OFFER Schema and tests size sensitivity only.
- Key generation, certificate-path validation, remote key lookup, revocation checking and network transport are excluded.
- ES256 randomness can vary internally; signature length remains fixed at 64 raw bytes.
