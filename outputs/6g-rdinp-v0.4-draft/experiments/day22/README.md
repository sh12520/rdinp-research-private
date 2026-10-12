# Day 22 — observation-only adaptive empirical slack

This experiment compares an adaptive posterior policy with fixed 30, 50 and 65 ms reservation slacks under the Day-20 Gilbert–Elliott profiles.

The adaptive policy reads only PROPOSE attempt outcomes available before the responder signs OFFER. It never reads COMMIT or ACK outcomes. Its output is always labelled `EMPIRICAL_PROBABILISTIC` and is never eligible for deterministic admission.

Predeclared decision rule:

```text
P(BAD at first COMMIT attempt) < 0.10       → 30 ms
0.10 ≤ P(BAD) < 0.25                       → 50 ms
P(BAD) ≥ 0.25                              → 65 ms
```

Run:

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day22\Test-AdaptiveSlackStudy.ps1'
```

Result: 12,000 paired policy-runs. The adaptive policy did not outperform the Day-20 per-Profile fixed choice and is stopped after this ablation. See `analysis-output/` and `../../../2026-09-09--adaptive-slack--r01--stop-decision.md`.
