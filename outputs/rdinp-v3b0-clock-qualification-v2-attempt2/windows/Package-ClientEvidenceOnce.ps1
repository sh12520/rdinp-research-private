Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    if (-not (Test-Path .\data\CLIENT-SUCCESS)) { throw 'client success evidence is missing' }
    foreach ($path in @(
        '.\rdinp-v3b0-clock-client-evidence.tar.gz',
        '.\rdinp-v3b0-clock-client-evidence.tar.gz.sha256',
        '.\rdinp-v3b0-clock-client-evidence.tar.gz.partial',
        '.\rdinp-v3b0-clock-client-evidence.tar.gz.sha256.partial')) {
        if (Test-Path -LiteralPath $path) { throw "refusing to overwrite: $path" }
    }
    $partial = '.\rdinp-v3b0-clock-client-evidence.tar.gz.partial'
    tar -czf $partial .\data .\qualification-plan.json .\study-manifest.json
    if ($LASTEXITCODE -ne 0) { throw 'client evidence packaging failed' }
    Move-Item -LiteralPath $partial -Destination .\rdinp-v3b0-clock-client-evidence.tar.gz
    $archive = (Resolve-Path .\rdinp-v3b0-clock-client-evidence.tar.gz).Path
    $hash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText(
        "${archive}.sha256",
        "$hash  rdinp-v3b0-clock-client-evidence.tar.gz`n",
        (New-Object Text.UTF8Encoding($false)))
    Write-Output "client-evidence-path=$archive"
    Write-Output "client-evidence-bytes=$((Get-Item -LiteralPath $archive).Length)"
    Write-Output "client-evidence-sha256=$hash"
    Write-Output 'RDINP V3-B0 CLOCK CLIENT EVIDENCE PACKAGING: PASS'
}
finally { Pop-Location }
