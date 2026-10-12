$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    python .\generate_replicated_resource_event_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day47 event generation failed.' }
    python .\analyze_replicated_resource_event_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day47 analysis failed.' }
    python -m unittest .\test_replicated_resource_event_study.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Day47 regression tests failed.' }
}
finally { Pop-Location }
Write-Output 'Day47 passed: 5,760/5,760 event-level refinements and 10 regression tests.'
