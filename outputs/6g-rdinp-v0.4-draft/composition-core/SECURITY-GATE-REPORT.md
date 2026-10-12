# RDINP V0.4 composition security and wire-size gate

Date: 2026-09-20

Result: **PASS with a binding restriction**.

## Executed checks

- 7 logical objects: four composition messages and three terminal records.
- 2 detached ES256 formats per object: JWS Compact and COSE_Sign1.
- 14 independently verifiable public vectors.
- 84 security assertions: valid signature, property-order independence, and
  rejection of payload tampering, wrong scope, wrong nonce and wrong key.
- 14 checks that the ES256 raw signature is exactly 64 bytes.
- Independent public-key verification: 14/14 passed.

Private keys were ephemeral and were not written to disk. The saved SPKI public
key is test-only.

## Wire-size result

| Object | JWS bytes | JWS vs 1400 | COSE bytes | COSE headroom |
|---|---:|---:|---:|---:|
| `INTENT_REQUEST` | 1398 | +2 | 1234 | 166 |
| `INTENT_DECISION` | 1494 | -94 | 1330 | 70 |
| `COMMIT_REQUEST` | 1386 | +14 | 1222 | 178 |
| `COMMIT_RECEIPT` | 1475 | -75 | 1311 | 89 |

All three terminal records also fit both formats. The maximum complete COSE
signed-JCS object is 1330 bytes, leaving 70 bytes under the frozen 1400-byte
application datagram gate.

## Protocol decision

- The constrained UDP Profile MUST pin `COSE-SIGN1-DETACHED` with ES256.
- HTTP/JSON retains `JWS-COMPACT-DETACHED` with ES256.
- JWS is not admitted for this 1400-byte UDP Profile because
  `INTENT_DECISION` and `COMMIT_RECEIPT` exceed the limit.
- Exceeding `maxDatagramBytes` fails before resource mutation with
  `MESSAGE_SIZE_LIMIT_EXCEEDED`; IP fragmentation cannot preserve the declared
  single-datagram guarantee.

These are exact byte counts for the frozen examples and protected metadata.
They are not measurements of radio/header overhead or cryptographic WCET.

