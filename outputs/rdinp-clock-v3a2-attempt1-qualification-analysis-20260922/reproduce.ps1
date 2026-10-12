$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$analysisRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$sourceRoot = Join-Path (Split-Path -Parent $analysisRoot) "rdinp-clock-crosshost-retry-qualification-v3a2"

if (-not (Test-Path -LiteralPath $sourceRoot -PathType Container)) {
    throw "Missing frozen V3-A2 source result: $sourceRoot"
}

python (Join-Path $analysisRoot "analyze_v3a2_result.py") --source $sourceRoot
if ($LASTEXITCODE -ne 0) {
    throw "V3-A2 analysis validation failed with exit code $LASTEXITCODE"
}

Write-Output "RDINP V3-A2 ATTEMPT 1 QUALIFICATION ANALYSIS: PASS"

