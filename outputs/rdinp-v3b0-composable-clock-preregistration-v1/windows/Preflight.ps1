$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Root
$env:PYTHONDONTWRITEBYTECODE = "1"

$Python = (Get-Command python -ErrorAction Stop).Source

& $Python ".\verify_manifest.py" "."
if ($LASTEXITCODE -ne 0) { throw "manifest verification failed" }

& $Python ".\verify_plan.py" ".\v3b0-clock-plan.json"
if ($LASTEXITCODE -ne 0) { throw "plan verification failed" }

& $Python -m unittest discover -s tests -p "test_*.py" -v
if ($LASTEXITCODE -ne 0) { throw "unit tests failed" }

& $Python -c "from pathlib import Path; paths=list(Path('.').rglob('*.py')); [compile(p.read_text(encoding='utf-8'),str(p),'exec') for p in paths]; print('compiled=%d' % len(paths))"
if ($LASTEXITCODE -ne 0) { throw "source compilation failed" }

$Caches = @(Get-ChildItem -Recurse -File | Where-Object { $_.Extension -in @('.pyc', '.pyo') })
if ($Caches.Count -ne 0) { throw "compiled cache files are forbidden" }

$Runners = @(Get-ChildItem ".\linux", ".\windows" -File | Where-Object { $_.Name -match '^(?i:run[-_])' })
if ($Runners.Count -ne 0) { throw "formal runner unexpectedly present" }

Write-Output "RDINP V3-B0 COMPOSABLE CLOCK DESIGN WINDOWS PREFLIGHT: PASS"
Write-Output "FORMAL NETWORK RUN: BLOCKED"
Write-Output "V3-B COMPOSITION RUN: BLOCKED"
