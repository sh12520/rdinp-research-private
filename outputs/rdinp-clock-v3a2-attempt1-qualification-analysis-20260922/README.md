# RDINP V3-A2 Attempt 1 qualification analysis

This bundle is a read-only, reproducible analysis of the frozen cross-host V3-A2 result. It does not alter or rerun the experiment.

## Status

- Analysis validation: **PASS** (`valid=true`, `errors=[]`)
- Selected run: Attempt 1, `ELIGIBLE_CONFIRMATORY_RUN`
- Selection rule: first full run passing all eligibility and instrument-fidelity gates
- Decision: freeze Attempt 1; do not run Attempts 2 or 3

## Contents

- `analysis-report.md` — decision-oriented scientific interpretation in Chinese
- `stats-appendix.md` — metric definitions and descriptive statistics
- `figure-catalog.md` — purpose, observation, interpretation, and implication for every figure
- `analysis-validation.json` — independent exact checks
- `data/qualification-summary.json` — machine-readable analysis result
- `data/trial-metrics.csv` — one row per preregistered trial
- `data/source-hashes.json` — immutable source identities
- `figures/*.svg` — publication-ready vector figures
- `analyze_v3a2_result.py` — dependency-free reproduction script
- `reproduce.ps1` — local reproduction entry point

## Reproduce

From this directory in Windows PowerShell:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\reproduce.ps1
```

The source result is expected in the sibling directory `rdinp-clock-crosshost-retry-qualification-v3a2`.

