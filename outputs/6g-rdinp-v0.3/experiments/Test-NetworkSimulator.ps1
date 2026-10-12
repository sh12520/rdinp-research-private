$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    python -m unittest -v test_network_simulator.py
    python run_scenarios.py
}
finally {
    Pop-Location
}
