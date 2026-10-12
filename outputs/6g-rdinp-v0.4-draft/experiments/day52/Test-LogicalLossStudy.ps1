$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    node .\run_logical_loss_study.mjs
    if ($LASTEXITCODE -ne 0) { throw 'Logical-loss study failed.' }
    python .\analyze_logical_loss_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Logical-loss analysis failed.' }
    python -m unittest .\test_logical_loss_study.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Logical-loss regression tests failed.' }
}
finally { Pop-Location }
Write-Output 'Day52 passed: 240 logical-loss trials across bounded and B+1 request/response cases.'
