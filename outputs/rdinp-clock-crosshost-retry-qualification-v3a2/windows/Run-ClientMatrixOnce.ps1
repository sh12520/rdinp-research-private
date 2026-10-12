[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$ServerIp,
    [Parameter(Mandatory = $true)]
    [ValidateRange(1, 3)]
    [int]$AttemptOrdinal
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$finalExit = 1
Push-Location $root
try {
    $env:PYTHONDONTWRITEBYTECODE = '1'
    if (Test-Path .\data) { throw 'data already exists; refusing to rerun V3-A2 matrix.' }
    $manifestGate = @(python .\verify_manifest.py . 2>&1)
    if ($LASTEXITCODE -ne 0) { throw "package manifest verification failed: $($manifestGate -join ' ')" }
    $manifestSha = (Get-FileHash -LiteralPath .\study-manifest.json -Algorithm SHA256).Hash.ToLowerInvariant()
    $machineGuid = (Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Cryptography').MachineGuid
    if ([string]::IsNullOrWhiteSpace([string]$machineGuid)) { throw 'Windows MachineGuid is unavailable' }
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        $machineBytes = [Text.Encoding]::UTF8.GetBytes([string]$machineGuid)
        $machineIdSha256 = (($sha.ComputeHash($machineBytes) | ForEach-Object { $_.ToString('x2') }) -join '')
    }
    finally { $sha.Dispose() }
    New-Item -ItemType Directory -Path .\data | Out-Null
    [IO.File]::WriteAllLines(
        (Join-Path $root 'data\package-manifest-gate.json'),
        $manifestGate,
        (New-Object Text.UTF8Encoding($false)))
    $context = @()
    $context += 'osFamily=Windows'
    $context += "machineIdSha256=$machineIdSha256"
    $context += "utc=$([DateTime]::UtcNow.ToString('o'))"
    $context += "computer=$env:COMPUTERNAME"
    $context += "python=$(python --version 2>&1)"
    try {
        $os = Get-CimInstance Win32_OperatingSystem
        $context += "lastBootUpTime=$($os.LastBootUpTime.ToUniversalTime().ToString('o'))"
    }
    catch { $context += "boot-context-unavailable=$($_.Exception.Message)" }
    try { $context += (w32tm /query /status 2>&1) }
    catch { $context += "w32tm-unavailable=$($_.Exception.Message)" }
    [IO.File]::WriteAllLines(
        (Join-Path $root 'data\client-context.txt'),
        $context,
        (New-Object Text.UTF8Encoding($false)))

    python .\common\qualification_client.py `
      --host $ServerIp `
      --port 46061 `
      --plan .\qualification-plan.json `
      --attempt-timeout-ms 250 `
      --trial-deadline-ms 5000 `
      --matrix-deadline-ms 120000 `
      --spacing-ms 5 `
      --output-dir .\data\client
    $clientExit = $LASTEXITCODE
    $finalExit = $clientExit
    @("clientExitCode=$clientExit", "packageManifestSha256=$manifestSha", "attemptOrdinal=$AttemptOrdinal") |
      Set-Content -Encoding ASCII .\data\client-run.meta
    if ($clientExit -eq 0) {
        'RDINP V3-A2 CROSS-HOST RETRY CLIENT: COMPLETE' | Set-Content -Encoding ASCII .\data\CLIENT-SUCCESS
        Write-Output 'RDINP V3-A2 CROSS-HOST RETRY CLIENT: COMPLETE'
    }
    else {
        'RDINP V3-A2 CROSS-HOST RETRY CLIENT: FAILED' | Set-Content -Encoding ASCII .\data\CLIENT-FAILED
        Write-Output "RDINP V3-A2 CROSS-HOST RETRY CLIENT: FAILED exit=$clientExit"
    }
}
finally {
    Pop-Location
}
Write-Output "client-exit-code=$finalExit"
exit $finalExit
