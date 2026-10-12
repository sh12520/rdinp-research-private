# RDINP Standard Draft Validation Report

**Draft:** draft-rdinp-00  
**Wire version:** RDINP/1.0  
**Validation date:** 2026-08-15

## Automated Checks

| Check | Result |
|---|---|
| JSON syntax | PASS |
| JSON Schema Draft 2020-12 meta-validation | PASS |
| PROPOSE structural instance validation | PASS |
| Protocol Profile structural instance validation | PASS |
| OpenAPI 3.1.1 validation | PASS |
| External OpenAPI `$ref` resolution | PASS |
| Obsolete V0.2 filename/media/header identifiers | None found |

## Coverage Inventory

| Item | Count |
|---|---:|
| Numbered core specification sections | 23 |
| Protocol message variants | 10 |
| HTTP API paths | 5 |
| Initial message registry entries | 10 |
| Error registry entries | 18 |
| Resource type entries | 7 |
| Baseline conformance test cases | 55 |

## Manual Consistency Checks

- Wire protocol version is consistently `1.0`;
- Draft revision is consistently `draft-rdinp-00`;
- Media type is `application/rdinp+json;version=1.0`;
- Well-Known path is `/.well-known/rdinp`;
- Delivery-attempt header is `RDINP-Delivery-Attempt`;
- nonce is a signed top-level envelope member;
- detached JWS structure matches the v1.0 Schema;
- COMMIT is irreversible in prose, state tables and conformance tests;
- only R issues TERMINATE and terminal decisions;
- resource feasibility requires capacity lower bound, atomic reservation, fencing and lease coverage;
- HTTP success does not replace protocol success evidence.

## Not Yet Completed

The following are required before claiming external certification or submitting a mature standards proposal:

1. Cryptographically valid JCS/JWS test vectors;
2. TLA+/UPPAAL/SMT verification artifacts;
3. Two independent interoperable implementations;
4. Performance and deadline experiments under controlled wireless loss;
5. Independent security and privacy review;
6. Formal RFCXML or target standards-body template;
7. Official media type, Well-Known URI and registry assignments.

Example signature and digest strings remain structural placeholders and must not be used as security test vectors.
