[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    if (-not (Test-Path .\data\client\client-summary.json)) {
        throw 'client summary is missing'
    }
    if (-not (Test-Path .\data\client-run.meta)) {
        throw 'client run metadata is missing'
    }
    $archive = '.\rdinp-clock-v3a2-client-evidence.tar.gz'
    $sidecar = "${archive}.sha256"
    $partialArchive = "${archive}.partial"
    $partialSidecar = "${sidecar}.partial"
    foreach ($path in @($archive, $sidecar, $partialArchive, $partialSidecar)) {
        if (Test-Path -LiteralPath $path) {
            throw "evidence output already exists: $path"
        }
    }
    tar -czf $partialArchive .\data .\qualification-plan.json .\study-manifest.json
    if ($LASTEXITCODE -ne 0) { throw "client evidence packaging failed: $LASTEXITCODE" }
    $hash = (Get-FileHash -LiteralPath $partialArchive -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText(
        $partialSidecar,
        "$hash  rdinp-clock-v3a2-client-evidence.tar.gz`n",
        (New-Object Text.UTF8Encoding($false)))
    Move-Item -LiteralPath $partialArchive -Destination $archive
    Move-Item -LiteralPath $partialSidecar -Destination $sidecar
    Write-Output "client-evidence-path=$((Resolve-Path -LiteralPath $archive).Path)"
    Write-Output "client-evidence-bytes=$((Get-Item -LiteralPath $archive).Length)"
    Write-Output "client-evidence-sha256=$hash"
    Write-Output 'RDINP V3-A2 CLIENT EVIDENCE PACKAGING: PASS'
}
finally {
    Pop-Location
}
