$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$reference = Join-Path $here '..\..\reference'
Push-Location $here
try {
    python -m unittest discover -s . -p 'test_*.py' -v
    if ($LASTEXITCODE -ne 0) { throw 'Day27 simulator tests failed.' }
    python -m unittest discover -s $reference -p 'test_multi_resource_bundle.py' -v
    if ($LASTEXITCODE -ne 0) { throw 'Day27 atomic-ledger tests failed.' }
    python .\run_multi_resource_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day27 paired study failed.' }
}
finally {
    Pop-Location
}
