$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    python .\generate_replicated_resource_timing_grid.py
    if ($LASTEXITCODE -ne 0) { throw 'Day46 grid generation failed.' }
    python .\analyze_replicated_resource_timing.py
    if ($LASTEXITCODE -ne 0) { throw 'Day46 analysis failed.' }
    python -m unittest .\test_replicated_resource_timing.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Day46 regression tests failed.' }
}
finally { Pop-Location }
Write-Output 'Day46 passed: 5,760/5,760 deterministic deadline oracles and 10 regression tests.'
