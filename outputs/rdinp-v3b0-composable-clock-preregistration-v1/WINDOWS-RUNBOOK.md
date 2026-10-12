# Windows runbook

From the extracted package directory, run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\windows\Preflight.ps1"
```

This performs model and package checks only. It neither opens a UDP socket nor
issues a real certificate.
