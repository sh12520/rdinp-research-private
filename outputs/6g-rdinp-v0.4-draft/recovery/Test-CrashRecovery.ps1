$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

Push-Location $here
try {
    python -m unittest -v .\test_crash_recovery.py
    if ($LASTEXITCODE -ne 0) { throw 'Crash-recovery fault-injection tests failed.' }
}
finally {
    Pop-Location
}

Write-Output 'RDINP crash recovery passed: 14 process-crash and replay tests.'
