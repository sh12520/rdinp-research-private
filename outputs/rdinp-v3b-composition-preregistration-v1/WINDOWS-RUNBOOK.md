# Windows runbook — design/preflight only

This version contains no formal runner.

```powershell
cd .\rdinp-v3b-composition-preregistration-v1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\windows\Preflight.ps1
```

Required outcome:

```text
RDINP V3-B COMPOSITION DESIGN WINDOWS PREFLIGHT: PASS
FORMAL RUN: BLOCKED
```

The included Clock V2 fixture must be rejected. It is not an input for a formal
trial.
