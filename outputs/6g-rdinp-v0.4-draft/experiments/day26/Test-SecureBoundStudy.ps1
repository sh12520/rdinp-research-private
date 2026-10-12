$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    python -m unittest discover -s . -p 'test_*.py' -v
    if ($LASTEXITCODE -ne 0) { throw 'Day26 unit tests failed.' }
    python .\run_secure_bound_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day26 finite-grid study failed.' }
}
finally {
    Pop-Location
}
