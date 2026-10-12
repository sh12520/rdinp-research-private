# Day38 — Proof transport mechanism Pareto study

This study compares whole-message ARQ, sequential fragment ARQ, block FEC and hybrid FEC+ARQ under the same proof, link and per-proof-block erasure contract. It evaluates 1,296 profiles and 5,184 mechanism-profile pairs.

Run:

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day38\Test-TransportMechanismStudy.ps1'
```

The comparison is deterministic and finite-domain. Counts are not measured wireless probabilities, and the fixed FEC processing bounds still require hardware certification.
