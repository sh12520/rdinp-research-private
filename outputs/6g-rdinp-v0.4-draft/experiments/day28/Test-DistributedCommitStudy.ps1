$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$reference = Join-Path $here '..\..\reference'
$conformance = Join-Path $here '..\..\conformance'
Push-Location $here
try {
    python -m unittest discover -s . -p 'test_*.py' -v
    if ($LASTEXITCODE -ne 0) { throw 'Day28 finite-model tests failed.' }
    python -m unittest discover -s $reference -p 'test_distributed_bundle_commit.py' -v
    if ($LASTEXITCODE -ne 0) { throw 'Day28 persistent decision-log tests failed.' }
    python -m unittest discover -s $conformance -p 'test_distributed_commit_conformance.py' -v
    if ($LASTEXITCODE -ne 0) { throw 'Day28 distributed-interface tests failed.' }
    python .\run_distributed_commit_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day28 finite-domain study failed.' }
}
finally {
    Pop-Location
}
