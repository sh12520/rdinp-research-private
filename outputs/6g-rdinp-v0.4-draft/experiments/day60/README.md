# Day60 — deterministic transport/resource composition

Day60 is the next experiment after the independent Day58 transport and Day59 resource-semantics gates passed. Phase A freezes a 72-trial composition matrix before runtime code is written. It tests one interaction: whether bounded initial-burst loss and a single resource-epoch transition preserve deterministic, resource-safe negotiation.

Current status: **PHASE B2 UDP/SQLite implemented; timing host qualification pending.** The original B1 reference passed its semantic tests, but its deadline claim is superseded by the counterexamples in `runtime-v2/`. Local real-UDP development run3 passed 71/72 rows. No Day60 kernel experiment has run.

2026-09-20 server update: the ordinary-user Linux UDP/SQLite diagnostic passed 72/72 rows with the exact 36/18/18 terminal distribution. Maximum client elapsed time was 170.142707 ms and maximum send jitter was 0.184702 ms. Phase B2 host qualification therefore passes. `kernelExperimentRuns=0` and no PCAP was captured; formal kernel-package implementation is the next gate. Strict analysis is in `server-diagnostic-analysis/`.

The 362-file diagnostic archive `rdinp-day60-b2-server-udp-run1-20260920.tar.gz` (144,300 bytes; SHA-256 `b5b229d68d23f24475e21a1c846300933b0051e066cd5b365b50816b744baed3`) has been downloaded and independently verified. All 72 SQLite ledgers pass integrity checks, the evidence-tree SHA-256 matches, and the full per-trial analysis is in `server-diagnostic-analysis/full-evidence-analysis-v1/`.

Artifacts:

- `runtime-v2/` — actual UDP/SQLite candidate, revised timing, negative tests, and server diagnostic;
- `runtime-v2/DEVELOPMENT-RECORD.md` — timing correction and retained local failures;

- `research-question.md` — falsifiable question and claim boundary;
- `composition-matrix-freeze.md` — factors, semantics, deadlines, packet formulas and hypotheses;
- `composition_oracle.py` — single executable source of expected trial outcomes;
- `composition_runtime.py` — deterministic application/resource state-machine reference;
- `build_matrix_plan.py` — deterministic TSV/JSON generator;
- `run_reference_matrix.py` — executes all 72 trials without a network or kernel injector;
- `matrix-plan.tsv` and `matrix-plan.json` — generated 72-trial preregistration;
- `test_day60_design.py` — design and mutation-rejection regression;
- `test_day60_runtime.py` — exactly-once, fail-closed, release and wire-oracle regression;
- `reference-output/` — generated 72/72-valid reference results and ordered event traces;
- `phase-b1-reference-report.md` — result decision, invariants and empirical claim boundary;
- `Test-Design.ps1` — compile, test and generation gate.

Run Phase-A verification from the repository root:

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day60\Test-Design.ps1'
```

Expected terminal marker:

```text
DAY60 COMPOSITION PHASE B1 REFERENCE RUNTIME: PASS
```

Passing this marker authorizes Phase B2 namespace/client/server integration. It does not authorize a privileged experiment yet.
