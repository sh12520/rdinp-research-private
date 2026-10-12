# Day 11 parameter study

This study contains three predeclared comparisons:

1. analytical bound versus executable worst-case trace;
2. RDINP timing admission versus a constructed A2A-style best-effort exchange;
3. atomic tentative reservation versus concurrent stale resource reads.

The baseline is not the normative A2A protocol and must not be described as an A2A implementation benchmark.

Run from the repository root:

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.3\experiments\day11\Test-ParameterStudy.ps1'
```

Outputs are written to `data/` and `analysis-output/`. Figures are dependency-free SVG vector graphics. Random seeds and the unit of analysis are recorded in the statistical appendix.
