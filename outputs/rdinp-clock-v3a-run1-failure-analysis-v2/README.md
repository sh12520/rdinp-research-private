# RDINP V3-A run 1 failure-analysis bundle

This bundle is a read-only, reproducible analysis of the paired Windows-client
and Ubuntu-host partial-failure archives from 2026-09-21.

## Decision

- Analysis integrity: **PASS**
- Formal V3-A qualification: **NO**
- Run classification: `INVALID_CONFIRMATORY_RUN_UNCONTROLLED_INGRESS_GAP`
- Localized diagnosis: `CLIENT_TO_RELAY_INGRESS_GAP`

The diagnosis is deliberately limited to the observable application-layer
boundary. No packet capture exists for this run, so the evidence cannot assign
the gap to a specific kernel, NIC, network segment, queue, or socket buffer.

## Contents

- `analysis-report.md` — evidence-backed narrative and decision
- `failure-analysis.json` — machine-readable exact layer differences
- `analysis-validation.json` — integrity and diagnosis gates
- `stats-appendix.md` — descriptive-only statistical scope
- `figure-catalog.md` — figure observations and decision implications
- `figures/` — SVG and PNG figures
- `v3a2-revision-requirements.md` — frozen requirements for the next package
- `source-hashes.json` — source archive paths, sizes, and hashes
- `analyze_failure.py` — reproducible analyzer

The two source archives are intentionally not duplicated in this bundle; their
SHA-256 identities are recorded in `source-hashes.json`.
