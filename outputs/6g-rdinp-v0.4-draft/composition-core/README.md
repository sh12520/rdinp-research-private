# RDINP V0.4 composition core

This directory freezes the Day60-validated composition mechanism as a focused
protocol candidate. It defines the deterministic Profile, four signed logical
messages, terminal evidence, HTTP binding, A2A mapping and executable semantic
checks. It does not replace the broader V0.4 registry until registry integration
and cross-host clock validation are complete.

Primary artifacts:

- `RDINP-COMPOSITION-CORE-V0.4.md` — normative mechanism and guarantees;
- `rdinp-composition-profile.schema.json` — frozen timing/resource Profile;
- `rdinp-composition-message.schema.json` — four signed logical messages;
- `rdinp-terminal-record.schema.json` — four non-collapsible terminal outcomes;
- `rdinp-composition-error.schema.json` — fail-closed error vocabulary;
- `rdinp-composition.openapi.yaml` — HTTP interface binding;
- `a2a-composition-extension.schema.json` — A2A structured data Part mapping;
- `interface-matrix.csv` — operation/input/output/idempotency map;
- `FREEZE-RECORD.md` — frozen choices, admitted evidence and release gates;
- `registry-extension.json` — compatibility-preserving root registry entry;
- `REGISTRY-INTEGRATION-REPORT.md` — preserved counts and executed gates;
- `SECURITY-GATE-REPORT.md` — real ES256 vectors and JWS/COSE binding decision;
- `CLOCK-GATE-REPORT.md` — bounded-offset arithmetic, probe status and claim boundary;
- `INTEROP-GATE-REPORT.md` — independent Python/Node adapter agreement;
- `examples/` — positive protocol vectors;
- `conformance/` — schema, semantic, negative and interface checks.
- `security/` — real ES256/JCS vectors, negative checks and 1400-byte gate.
- `clock-sync/` — bounded-offset certificate Schema, arithmetic and cross-host plan.
- `interop/` — independent Python/Node OpenAPI and A2A terminal mapping check.

Run conformance checks:

```powershell
pwsh -NoProfile -File .\conformance\Test-CompositionCore.ps1
```

Rebuild the hash manifest after an intentional change:

```powershell
python .\build_integration_manifest.py
python .\build_manifest.py
```
