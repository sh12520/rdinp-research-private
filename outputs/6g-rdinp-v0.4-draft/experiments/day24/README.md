# Day 24 — concurrent contention and bounded resource change

Four paired mechanisms are compared:

- constructed one-shot message exchange;
- constructed fixed-timeout retry;
- RDINP without `REVOKE_PENDING`;
- full RDINP V0.4.

The constructed baselines isolate mechanisms and are not normative A2A implementations.

The resource Profile observes capacity 100, declares a maximum drop of 25, and therefore admits deterministic RDINP work against lower bound 75. A scenario may undergo one actual drop of 5–25 units. The grid varies concurrency, change probability and packet loss.

Completed result:

- 57,600 method-runs across 48 conditions;
- full RDINP capacity violations: 0/14,400;
- full RDINP lower-bound violations: 0/14,400;
- full RDINP in-flight preservation: 3,827/3,827;
- no-pending ablation in-flight preservation: 0/3,827;
- seven simulator tests pass and all four SVG figures parse as XML.

Primary analysis artifacts are under `analysis-output/`; seed-level data, condition summaries, paired contrasts and an illustrative common-tape trace are under `data/`.

Run:

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day24\Test-ConcurrentResourceStudy.ps1'
```
