$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    node .\run_http_study.mjs
    if ($LASTEXITCODE -ne 0) { throw 'HTTP fault study failed.' }
    python .\analyze_http_fault_study.py
    if ($LASTEXITCODE -ne 0) { throw 'HTTP fault analysis failed.' }
    python -m unittest .\test_http_fault_study.py -v
    if ($LASTEXITCODE -ne 0) { throw 'HTTP fault regression tests failed.' }
}
finally { Pop-Location }
Write-Output 'Day51 passed: 160 HTTP process-boundary trials across eight deterministic and fault scenarios.'
