$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    python -m unittest -v test_parameter_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day-11 unit tests failed.' }
    python run_parameter_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day-11 parameter study failed.' }
}
finally {
    Pop-Location
}
