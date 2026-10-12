# Day37 — Discrete-event fragment-network validation

This study executes 216 admitted proof-timing contracts under seven deterministic fragment/ACK trajectories. It checks calculated-bound completion, duplicate suppression, stale-arrival handling, exactly-once learning and fail-closed termination after a deliberate `B_frag+1` breach.

Run from the repository root:

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day37\Test-FragmentNetworkStudy.ps1'
```

Primary outputs are `data/trajectory-results.csv`, `analysis-output/study-summary.json`, the analysis report and three SVG figures. Counts are a complete finite-domain census, not empirical radio probabilities.
