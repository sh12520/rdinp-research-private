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
    $env:PYTHONDWRITEBYTECODE = '1'
    if (-not (Test-Path .\data\CLIENT-SUCCESS)) { throw 'client success evidence is missing' }
    if (-not (Test-Path -LiteralPath $hostSidecarPath)) { throw 'host evidence SHA-256 sidecar is missing' }
    foreach ($path in @(
        '.\analysis', '.\trusted',
        '.\rdinp-v3b0-clock-qualification-result.tar.gz',
        '.\rdinp-v3b0-clock-qualification-result.tar.gz.sha256',
        '.\rdinp-v3b0-clock-qualification-result.tar.gz.partial',
        '.\rdinp-v3b0-clock-qualification-result.tar.gz.sha256.partial')) {
        if (Test-Path -LiteralPath $path) { throw "refusing to overwrite: $path" }
    }

    $expectedHash = ((Get-Content -LiteralPath $hostSidecarPath -Raw).Trim() -split '\s+')[0].ToLowerInvariant()
    $actualHash = (Get-FileHash -LiteralPath $hostArchivePath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($expectedHash -ne $actualHash) { throw 'host evidence archive SHA-256 mismatch' }

    New-Item -ItemType Directory -Path .\analysis\host-evidence | Out-Null
    tar -xzf $hostArchivePath -C .\analysis\host-evidence
    if ($LASTEXITCODE -ne 0) { throw 'host evidence extraction failed' }
    if (-not (Test-Path .\analysis\host-evidence\data\HOST-SUCCESS)) {
        throw 'host success evidence is missing'
    }
    $localManifestHash = (Get-FileHash .\study-manifest.json -Algorithm SHA256).Hash.ToLowerInvariant()
    $hostManifestHash = (Get-FileHash .\analysis\host-evidence\study-manifest.json -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($hostManifestHash -ne $localManifestHash) { throw 'host/client package manifest mismatch' }
    $localPlanHash = (Get-FileHash .\qualification-plan.json -Algorithm SHA256).Hash.ToLowerInvariant()
    $hostPlanHash = (Get-FileHash .\analysis\host-evidence\qualification-plan.json -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($hostPlanHash -ne $localPlanHash) { throw 'host/client qualification plan mismatch' }

    $provenance = [ordered]@{
        hostArchiveFileName = [IO.Path]::GetFileName($hostArchivePath)
        hostArchiveBytes = (Get-Item -LiteralPath $hostArchivePath).Length
        hostArchiveSha256 = $actualHash
        packageManifestSha256 = $localManifestHash
        qualificationPlanFileSha256 = $localPlanHash
    }
    [IO.File]::WriteAllText(
        (Join-Path $root 'analysis\host-archive-provenance.json'),
        (($provenance | ConvertTo-Json -Depth 3) + "`n"),
        (New-Object Text.UTF8Encoding($false)))

    $rawPartial = '.\analysis\raw-evidence.tar.gz.partial'
    tar --exclude='__pycache__' --exclude='*.pyc' -czf $rawPartial `
      .\data `
      .\analysis\host-evidence\data `
      .\analysis\host-archive-provenance.json
    if ($LASTEXITCODE -ne 0) { throw 'raw evidence packaging failed' }
    Move-Item -LiteralPath $rawPartial -Destination .\analysis\raw-evidence.tar.gz
    $rawHash = (Get-FileHash .\analysis\raw-evidence.tar.gz -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText(
        (Join-Path $root 'analysis\raw-evidence.tar.gz.sha256'),
        "$rawHash  raw-evidence.tar.gz`n",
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
        Write-Output "RDINP V3-B0 COMBINED QUALIFICATION: FAILED exit=$analysisExit"
        exit $analysisExit
    }
    'RDINP V3-B0 COMBINED QUALIFICATION: PASS' |
      Set-Content -Encoding ASCII .\analysis\ANALYSIS-SUCCESS

    python .\build_qualification_report.py `
      --analysis .\analysis\qualification-analysis.json `
      --raw-evidence .\analysis\raw-evidence.tar.gz `
      --plan .\qualification-plan.json `
      --root . `
      --output-dir .\trusted
    if ($LASTEXITCODE -ne 0) { throw 'qualification report creation or activation failed' }

    $partialResult = '.\rdinp-v3b0-clock-qualification-result.tar.gz.partial'
    tar --exclude='__pycache__' --exclude='*.pyc' -czf $partialResult `
      .\data .\analysis .\trusted .\qualification-plan.json .\study-manifest.json `
      .\analyze_qualification.py .\build_manifest.py .\build_plan.py `
      .\build_qualification_report.py .\build_schemas.py .\verify_manifest.py `
      .\common .\tests .\schemas .\linux .\windows `
      .\README.md .\RESEARCH-QUESTION.md .\PREREGISTRATION.md `
      .\PROTOCOL-SPEC.md .\CLAIM-BOUNDARY.md .\FORMAL-ACTIVATION.md .\RUNBOOK.md
    if ($LASTEXITCODE -ne 0) { throw 'combined result packaging failed' }
    Move-Item -LiteralPath $partialResult -Destination .\rdinp-v3b0-clock-qualification-result.tar.gz
    $result = (Resolve-Path .\rdinp-v3b0-clock-qualification-result.tar.gz).Path
    $resultHash = (Get-FileHash -LiteralPath $result -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText(
        "${result}.sha256",
        "$resultHash  rdinp-v3b0-clock-qualification-result.tar.gz`n",
        (New-Object Text.UTF8Encoding($false)))
    Write-Output "result-path=$result"
    Write-Output "result-bytes=$((Get-Item -LiteralPath $result).Length)"
    Write-Output "result-sha256=$resultHash"
    Write-Output 'RDINP V3-B0 COMBINED QUALIFICATION AND PACKAGING: PASS'
}
finally { Pop-Location }
