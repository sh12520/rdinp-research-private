[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    python --version
    python -c "import sys; assert sys.version_info >= (3, 6)"
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.6+ is required.' }
    python .\verify_manifest.py .
    if ($LASTEXITCODE -ne 0) { throw 'Manifest verification failed.' }
    python -m unittest discover -s .\tests -p 'test_*.py' -v
    if ($LASTEXITCODE -ne 0) { throw 'Regression tests failed.' }
    if (Test-Path .\data) { throw 'data already exists; refusing to overwrite calibration evidence.' }
    Write-Output 'RDINP CROSS-HOST BOUNDED-RETRY CLOCK CALIBRATION V2 CLIENT PREFLIGHT: PASS'
}
finally {
    Pop-Location
}
