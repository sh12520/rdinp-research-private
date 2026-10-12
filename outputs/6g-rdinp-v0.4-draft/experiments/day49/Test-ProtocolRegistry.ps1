$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    python ..\day46\generate_replicated_resource_timing_grid.py
    if ($LASTEXITCODE -ne 0) { throw 'Admission-vector refresh failed.' }
    python .\generate_protocol_registry.py
    if ($LASTEXITCODE -ne 0) { throw 'Protocol registry generation failed.' }
    python .\analyze_protocol_registry.py
    if ($LASTEXITCODE -ne 0) { throw 'Protocol registry analysis failed.' }
    python -m unittest .\test_protocol_registry.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Protocol registry regression failed.' }
}
finally { Pop-Location }
Write-Output 'Day49 passed: 36 message types, 23 endpoints, 35 schemas and nine freeze gates.'
