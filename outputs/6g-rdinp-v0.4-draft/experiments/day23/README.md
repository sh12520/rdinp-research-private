# Day 23 — deterministic directional-bound sweep

This experiment exhaustively checks a finite grid for:

```text
H_X = B_X × R_X + D_X + P_X + 2ε
```

Grid:

- `B ∈ {0,1,2,3}`;
- `R ∈ {5,20,50} ms`;
- `D ∈ {5,25,100} ms`;
- `P ∈ {0,10,40} ms`;
- `ε ∈ {0,1,5} ms`.

For every one of 324 Profiles, the runner enumerates in-bound component points and six declared boundary classes: exact bound, guard short by 1 ms, `B+1` losses, `D+1 ms`, `P+1 ms`, and `2ε+1 ms`.

Run:

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day23\Test-DeterministicBoundStudy.ps1'
```

Result: 324 Profiles and 15,174 executable cases with zero verification failures, deadline violations, false successes outside assumptions, or theory/enumeration gaps. The boundary checks are also included in the V0.4 conformance runner.
