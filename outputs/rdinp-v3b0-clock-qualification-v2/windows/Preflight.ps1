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
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.6 compatibility compile failed' }
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\Parse-PowerShell.ps1
    if ($LASTEXITCODE -ne 0) { throw 'PowerShell 5.1 syntax check failed' }
    foreach ($path in @(
        '.\data', '.\analysis', '.\trusted',
        '.\rdinp-v3b0-clock-client-evidence.tar.gz',
        '.\rdinp-v3b0-clock-client-evidence.tar.gz.sha256',
        '.\rdinp-v3b0-clock-qualification-result.tar.gz',
        '.\rdinp-v3b0-clock-qualification-result.tar.gz.sha256')) {
        if (Test-Path -LiteralPath $path) { throw "output already exists: $path" }
    }
    Write-Output 'RDINP V3-B0 CLOCK QUALIFICATION WINDOWS PREFLIGHT: PASS'
    Write-Output 'V3-B composition remains blocked until combined qualification succeeds.'
}
finally { Pop-Location }
