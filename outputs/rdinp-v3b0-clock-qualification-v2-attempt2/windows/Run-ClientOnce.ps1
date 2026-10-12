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
    if (Test-Path .\data) { throw 'data already exists; refusing to rerun qualification' }
    $manifestGate = @(python .\verify_manifest.py . 2>&1)
    if ($LASTEXITCODE -ne 0) { throw "manifest verification failed: $($manifestGate -join ' ')" }
    $manifestSha = (Get-FileHash -LiteralPath .\study-manifest.json -Algorithm SHA256).Hash.ToLowerInvariant()
    $machineGuid = [string](Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Cryptography').MachineGuid
    if ([string]::IsNullOrWhiteSpace($machineGuid)) { throw 'Windows MachineGuid is unavailable' }
    $os = Get-CimInstance Win32_OperatingSystem
    $lastBootUtc = $os.LastBootUpTime.ToUniversalTime().ToString('o')
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        $machineBytes = [Text.Encoding]::UTF8.GetBytes($machineGuid)
        $machineIdSha256 = (($sha.ComputeHash($machineBytes) | ForEach-Object { $_.ToString('x2') }) -join '')
        $bootBytes = [Text.Encoding]::UTF8.GetBytes("$machineGuid|$lastBootUtc")
        $clientBootId = (($sha.ComputeHash($bootBytes) | ForEach-Object { $_.ToString('x2') }) -join '')
    }
    finally { $sha.Dispose() }
    $clientId = "windows-$machineIdSha256"

    New-Item -ItemType Directory -Path .\data | Out-Null
    [IO.File]::WriteAllLines(
        (Join-Path $root 'data\package-manifest-gate.json'),
        $manifestGate,
        (New-Object Text.UTF8Encoding($false)))
    $context = @(
        'osFamily=Windows',
        "attemptOrdinal=$AttemptOrdinal",
        "packageManifestSha256=$manifestSha",
        "machineIdSha256=$machineIdSha256",
        "clientId=$clientId",
        "clientBootId=$clientBootId",
        "lastBootUpTimeUtc=$lastBootUtc",
        "utc=$([DateTime]::UtcNow.ToString('o'))",
        "computer=$env:COMPUTERNAME",
        "python=$(python --version 2>&1)"
    )
    try { $context += (w32tm /query /status 2>&1) }
    catch { $context += "w32tm-unavailable=$($_.Exception.Message)" }
    [IO.File]::WriteAllLines(
        (Join-Path $root 'data\client-context.txt'),
        $context,
        (New-Object Text.UTF8Encoding($false)))

    python .\common\clock_client.py `
      --host $ServerIp --port 46071 `
      --plan .\qualification-plan.json `
      --attempt-timeout-ms 250 --matrix-deadline-ms 60000 --spacing-ms 5 `
      --attempt-ordinal $AttemptOrdinal `
      --client-id $clientId --client-boot-id $clientBootId `
      --output-dir .\data\client
    $clientExit = $LASTEXITCODE
    $finalExit = $clientExit
    @(
        "clientExitCode=$clientExit",
        "packageManifestSha256=$manifestSha",
        "attemptOrdinal=$AttemptOrdinal",
        "clientId=$clientId",
        "clientBootId=$clientBootId"
    ) | Set-Content -Encoding ASCII .\data\client-run.meta
    if ($clientExit -eq 0) {
        'RDINP V3-B0 CLOCK QUALIFICATION CLIENT: COMPLETE' |
          Set-Content -Encoding ASCII .\data\CLIENT-SUCCESS
        Write-Output 'RDINP V3-B0 CLOCK QUALIFICATION CLIENT: COMPLETE'
    }
    else {
        'RDINP V3-B0 CLOCK QUALIFICATION CLIENT: FAILED' |
          Set-Content -Encoding ASCII .\data\CLIENT-FAILED
        Write-Output "RDINP V3-B0 CLOCK QUALIFICATION CLIENT: FAILED exit=$clientExit"
    }
}
finally { Pop-Location }
Write-Output "client-exit-code=$finalExit"
exit $finalExit
