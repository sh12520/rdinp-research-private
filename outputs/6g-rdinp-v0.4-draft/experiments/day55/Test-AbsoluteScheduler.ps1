param([switch]$Rerun)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    if ($Rerun) {
        node --trace-uncaught .\run_absolute_scheduler_study.mjs
        if ($LASTEXITCODE -ne 0) { throw 'Absolute scheduler safety execution failed.' }
    }
    python .\analyze_absolute_scheduler.py
    if ($LASTEXITCODE -ne 0) { throw 'Absolute scheduler analysis failed.' }
    python -m unittest .\test_absolute_scheduler.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Absolute scheduler regression failed.' }
}
finally { Pop-Location }
Write-Output 'Day55 passed safety audit; deterministic timing remains BLOCKED_LOCAL_SCHEDULER_BOUND.'
