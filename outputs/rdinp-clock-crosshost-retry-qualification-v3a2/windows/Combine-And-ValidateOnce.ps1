[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$HostEvidenceArchive
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path -LiteralPath $HostEvidenceArchive)) { throw 'host evidence archive is missing' }
$hostArchivePath = (Resolve-Path -LiteralPath $HostEvidenceArchive).Path
$hostSidecarPath = "${hostArchivePath}.sha256"
Push-Location $root
try {
    $env:PYTHONDONTWRITEBYTECODE = '1'
    if (-not (Test-Path .\data\CLIENT-SUCCESS)) { throw 'client success evidence is missing' }
    if (-not (Test-Path -LiteralPath $hostSidecarPath)) { throw 'host evidence SHA-256 sidecar is missing' }
    if (Test-Path .\analysis) { throw 'analysis directory already exists; refusing to overwrite' }
    if (Test-Path .\rdinp-clock-crosshost-retry-qualification-v3a2-result.tar.gz) {
        throw 'combined result archive already exists; refusing to overwrite'
    }
    if (Test-Path .\rdinp-clock-crosshost-retry-qualification-v3a2-result.tar.gz.sha256) {
        throw 'combined result hash sidecar already exists; refusing to overwrite'
    }
    if (Test-Path .\rdinp-clock-crosshost-retry-qualification-v3a2-result.tar.gz.partial) {
        throw 'partial combined result archive already exists; refusing to overwrite'
    }
    if (Test-Path .\rdinp-clock-crosshost-retry-qualification-v3a2-result.tar.gz.sha256.partial) {
        throw 'partial combined result hash already exists; refusing to overwrite'
    }

    $expectedHash = ((Get-Content -LiteralPath $hostSidecarPath -Raw).Trim() -split '\s+')[0].ToLowerInvariant()
    $actualHash = (Get-FileHash -LiteralPath $hostArchivePath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($expectedHash -ne $actualHash) { throw 'host evidence archive SHA-256 mismatch' }

    New-Item -ItemType Directory -Path .\analysis\host-evidence | Out-Null
    tar -xzf $hostArchivePath -C .\analysis\host-evidence
    if ($LASTEXITCODE -ne 0) { throw "host evidence extraction failed: $LASTEXITCODE" }
    if (-not (Test-Path .\analysis\host-evidence\data\HOST-SUCCESS)) {
        throw 'extracted host success evidence is missing'
    }
    $localManifestHash = (Get-FileHash -LiteralPath .\study-manifest.json -Algorithm SHA256).Hash.ToLowerInvariant()
    $hostManifestHash = (Get-FileHash -LiteralPath .\analysis\host-evidence\study-manifest.json -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($hostManifestHash -ne $localManifestHash) { throw 'host/client package manifest mismatch' }
    $provenance = [ordered]@{
        hostArchiveFileName = [IO.Path]::GetFileName($hostArchivePath)
        hostArchiveBytes = (Get-Item -LiteralPath $hostArchivePath).Length
        hostArchiveSha256 = $actualHash
        hostSidecarFileName = [IO.Path]::GetFileName($hostSidecarPath)
        packageManifestSha256 = $localManifestHash
    }
    [IO.File]::WriteAllText(
        (Join-Path $root 'analysis\host-archive-provenance.json'),
        (($provenance | ConvertTo-Json -Depth 3) + "`n"),
        (New-Object Text.UTF8Encoding($false)))

    python .\analyze_qualification.py `
      --plan .\qualification-plan.json `
      --client-data .\data `
      --host-data .\analysis\host-evidence\data `
      --output .\analysis\qualification-analysis.json `
      --require-cross-host
    $analysisExit = $LASTEXITCODE
    "analysisExitCode=$analysisExit" | Set-Content -Encoding ASCII .\analysis\analysis-run.meta
    if ($analysisExit -ne 0) {
        Write-Output "RDINP V3-A2 COMBINED VALIDATION: FAILED exit=$analysisExit"
        exit $analysisExit
    }
    'RDINP V3-A2 COMBINED VALIDATION: PASS' | Set-Content -Encoding ASCII .\analysis\ANALYSIS-SUCCESS

    $partialResult = '.\rdinp-clock-crosshost-retry-qualification-v3a2-result.tar.gz.partial'
    tar -czf $partialResult `
      .\data `
      .\analysis `
      .\qualification-plan.json `
      .\study-manifest.json `
      .\analyze_qualification.py `
      .\build_manifest.py `
      .\verify_manifest.py `
      .\common `
      .\tests `
      .\linux `
      .\windows `
      .\PREREGISTRATION.md `
      .\FORMAL-PROOF.md `
      .\RESEARCH-PROPOSAL.md `
      .\THREAT-MODEL.md `
      .\README.md `
      .\RUNBOOK.md
    if ($LASTEXITCODE -ne 0) { throw "combined result packaging failed: $LASTEXITCODE" }
    Move-Item -LiteralPath $partialResult -Destination .\rdinp-clock-crosshost-retry-qualification-v3a2-result.tar.gz
    $result = (Resolve-Path .\rdinp-clock-crosshost-retry-qualification-v3a2-result.tar.gz).Path
    $resultHash = (Get-FileHash -LiteralPath $result -Algorithm SHA256).Hash.ToLowerInvariant()
    $line = "$resultHash  rdinp-clock-crosshost-retry-qualification-v3a2-result.tar.gz`n"
    $partialSidecar = "${result}.sha256.partial"
    [IO.File]::WriteAllText(
        $partialSidecar,
        $line,
        (New-Object Text.UTF8Encoding($false)))
    Move-Item -LiteralPath $partialSidecar -Destination "${result}.sha256"
    Write-Output "result-path=$result"
    Write-Output "result-bytes=$((Get-Item -LiteralPath $result).Length)"
    Write-Output "result-sha256=$resultHash"
    Write-Output 'RDINP V3-A2 COMBINED VALIDATION AND PACKAGING: PASS'
}
finally {
    Pop-Location
}
