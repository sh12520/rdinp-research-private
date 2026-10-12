[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$ServerIp
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$finalExit = 1
Push-Location $root
try {
    if (Test-Path .\data) { throw 'data already exists; refusing to rerun calibration.' }
    New-Item -ItemType Directory -Path .\data | Out-Null
    $context = @()
    $context += "utc=$([DateTime]::UtcNow.ToString('o'))"
    $context += "computer=$env:COMPUTERNAME"
    $context += "python=$(python --version 2>&1)"
    try { $context += (w32tm /query /status 2>&1) } catch { $context += "w32tm-unavailable=$($_.Exception.Message)" }
    $context | Set-Content -Encoding UTF8 .\data\client-clock-context.txt

    python .\common\clock_probe_client.py `
      --host $ServerIp `
      --port 46061 `
      --samples 25 `
      --burst-bound 2 `
      --attempt-timeout-ms 250 `
      --spacing-ms 100 `
      --overall-deadline-ms 70000 `
      --max-one-way-delay-ms 100 `
      --timestamp-error-ms 2 `
      --max-relative-drift-ppm 100 `
      --valid-for-ms 1000 `
      --profile-max-clock-offset-ms 100 `
      --initiator-id windows-calibration-client `
      --responder-id ubuntu-calibration-server `
      --certificate-output .\data\client-certificate.json `
      --events-output .\data\client-events.jsonl
    $probeExit = $LASTEXITCODE
    $finalExit = $probeExit
    if (-not (Test-Path .\data\client-certificate.json)) {
        throw "Clock probe failed without certificate evidence; exit=$probeExit"
    }
    if (-not (Test-Path .\data\client-events.jsonl)) {
        throw "Clock probe failed without event evidence; exit=$probeExit"
    }
    "probeExitCode=$probeExit" | Set-Content -Encoding ASCII .\data\client-run.meta
    if ($probeExit -eq 0) {
        'RDINP CROSS-HOST BOUNDED-RETRY CLOCK CLIENT: COMPLETE' | Set-Content -Encoding ASCII .\data\CLIENT-SUCCESS
        Write-Output 'RDINP CROSS-HOST BOUNDED-RETRY CLOCK CLIENT: COMPLETE'
    }
    else {
        'RDINP CROSS-HOST BOUNDED-RETRY CLOCK CLIENT: FAILED' | Set-Content -Encoding ASCII .\data\CLIENT-FAILED
        Write-Output "RDINP CROSS-HOST BOUNDED-RETRY CLOCK CLIENT: FAILED exit=$probeExit"
    }
}
finally {
    Pop-Location
}
Write-Output "probe-exit-code=$finalExit"
exit $finalExit
