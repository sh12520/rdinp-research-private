Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $env:PYTHONDONTWRITEBYTECODE = '1'
    python --version
    python .\verify_manifest.py .
    if ($LASTEXITCODE -ne 0) { throw 'manifest verification failed' }
    python -m unittest discover -v -s tests -p 'test*.py'
    if ($LASTEXITCODE -ne 0) { throw 'regression tests failed' }
    python .\tests\compile_sources.py
    if ($LASTEXITCODE -ne 0) { throw 'Python compatibility compile failed' }
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\Parse-PowerShell.ps1
    if ($LASTEXITCODE -ne 0) { throw 'PowerShell 5.1 syntax check failed' }
    if (Test-Path .\data) { throw 'data already exists' }
    if (Test-Path .\analysis) { throw 'analysis already exists' }
    if (Test-Path .\rdinp-clock-crosshost-retry-qualification-v3a2-result.tar.gz) {
        throw 'result archive already exists'
    }
    if (Test-Path .\rdinp-clock-v3a2-client-evidence.tar.gz) {
        throw 'client evidence archive already exists'
    }
    Write-Output 'RDINP V3-A2 CROSS-HOST RETRY WINDOWS PREFLIGHT: PASS'
}
finally {
    Pop-Location
}
