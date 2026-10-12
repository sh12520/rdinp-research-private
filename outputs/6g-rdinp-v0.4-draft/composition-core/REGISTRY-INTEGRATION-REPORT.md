# RDINP V0.4 composition registry integration report

Date: 2026-09-20

Result: **PASS**.

The composition core is registered exactly once under
`protocol-registry-v0.4-draft.json#/extensions`. The Day49 first-stage frozen
inventory remains unchanged, so its historical generator and assertions remain
reproducible.

## Preserved first-stage inventory

| Registry item | Frozen count |
|---|---:|
| Message types | 36 |
| Endpoints | 23 |
| Schemas | 35 |
| Error codes | 50 |
| State values | 112 |
| Signature scopes | 6 |
| OpenAPI documents | 12 |

## Composition extension inventory

| Extension item | Count |
|---|---:|
| Message types | 4 |
| Endpoints | 4 |
| Schemas | 5 |
| Error codes | 11 |
| Terminal states | 4 |
| Signature scopes | 1 |
| A2A mappings | 4 |

## Executed gates

- Root registry validates against `protocol-registry.schema.json`.
- All nine original registry freeze checks remain true.
- Day49 registry regression: 10/10 passed.
- Registry conformance regression: 3/3 passed.
- Composition schema vectors: 10/10 positive and 2/2 negative passed.
- Composition semantic checks: 30 positive and 2 negative passed.
- Registered artifacts resolve and extension counts match their arrays.
- Extension error and terminal-state inventories exactly match their Schemas.
- `ASSUMPTION_BOUND_EXCEEDED` remains mapped to A2A `FAILED`, never `REJECTED`.
- Dynamic discovery remains explicitly excluded.

The next release-candidate gate is cross-host validation of the
`BOUNDED_OFFSET` clock model, followed by real signature/wire-size vectors.

