$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    node --trace-uncaught .\run_udp_datagram_study.mjs
    if ($LASTEXITCODE -ne 0) { throw 'UDP datagram study failed.' }
    python .\analyze_udp_datagram_study.py
    if ($LASTEXITCODE -ne 0) { throw 'UDP datagram analysis failed.' }
    python -m unittest .\test_udp_datagram_study.py -v
    if ($LASTEXITCODE -ne 0) { throw 'UDP datagram regression tests failed.' }
}
finally { Pop-Location }
Write-Output 'Day53 passed: 144 real UDP datagram trials; kernel netem remains environment-blocked.'
