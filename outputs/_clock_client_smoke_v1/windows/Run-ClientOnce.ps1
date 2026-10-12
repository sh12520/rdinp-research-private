[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$ServerIp
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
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
      --port 46060 `
      --samples 25 `
      --spacing-ms 100 `
      --timeout-ms 2000 `
      --max-one-way-delay-ms 500 `
      --timestamp-error-ms 2 `
      --max-relative-drift-ppm 100 `
      --valid-for-ms 1000 `
      --profile-max-clock-offset-ms 2000 `
      --initiator-id windows-calibration-client `
      --responder-id ubuntu-calibration-server `
      --output .\data\client-certificate.json
    $probeExit = $LASTEXITCODE
    if (-not (Test-Path .\data\client-certificate.json)) {
        throw "Clock probe failed without evidence; exit=$probeExit"
    }
    "probeExitCode=$probeExit" | Set-Content -Encoding ASCII .\data\client-run.meta
    'RDINP CROSS-HOST CLOCK CALIBRATION CLIENT: COMPLETE' | Set-Content -Encoding ASCII .\data\CLIENT-COMPLETE
    Write-Output "probe-exit-code=$probeExit"
    Write-Output 'RDINP CROSS-HOST CLOCK CALIBRATION CLIENT: COMPLETE'
}
finally {
    Pop-Location
}

