# Day 12 burst-loss calibration

This study estimates the directional consecutive-loss bound `B` from separate training traces and evaluates it on held-out Gilbert–Elliott burst traces.

Strategies:

- `IID_TRAIN_MAX`: misspecified IID model with matched marginal loss;
- `GE_RUN_P95`: 95th percentile of observed GE loss-run lengths;
- `GE_TRAIN_MAX`: maximum observed GE loss run;
- `GE_MAX_PLUS_2`: observed GE maximum plus a two-loss guard margin.

All four are classified as `EMPIRICAL_PROBABILISTIC`. A measured maximum is not an enforceable deterministic bound.

Run:

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.3\experiments\day12\Test-BurstCalibration.ps1'
```

The script generates seed-level CSVs, paired statistics, SVG figures, PNG previews after QA, and a draft calibration-evidence JSON Schema for the future V0.4 profile extension.
