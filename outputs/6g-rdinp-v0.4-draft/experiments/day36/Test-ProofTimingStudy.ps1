$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = (Resolve-Path -LiteralPath (Join-Path $here '..\..')).Path

Push-Location $here
try {
    python .\generate_timing_grid.py
    if ($LASTEXITCODE -ne 0) { throw 'Day36 timing-grid generation failed.' }
    $timingSchema = Join-Path $root 'replica-proof-timing.schema.json'
    $resultSchema = Join-Path $root 'replica-proof-timing-result.schema.json'
    if (-not ((Get-Content -Raw -LiteralPath '.\data\timing-contract-vector.json') | Test-Json -SchemaFile $timingSchema -ErrorAction SilentlyContinue)) {
        throw 'Day36 timing contract failed Schema.'
    }
    if (-not ((Get-Content -Raw -LiteralPath '.\data\timing-result-vector.json') | Test-Json -SchemaFile $resultSchema -ErrorAction SilentlyContinue)) {
        throw 'Day36 timing result failed Schema.'
    }
    Write-Output '[Timing Schema通过] contract and admission result vectors'
    $binding = Get-Content -Raw -LiteralPath (Join-Path $root 'proof-timing.openapi.yaml')
    foreach ($required in @('/proof-timing/admit:', "'./replica-proof-timing.schema.json'", "'./replica-proof-timing-result.schema.json'")) {
        if (-not $binding.Contains($required)) { throw "Proof timing OpenAPI binding is missing: $required" }
    }
    Write-Output '[Timing OpenAPI通过] deterministic admission operation'

    python .\analyze_timing_grid.py
    if ($LASTEXITCODE -ne 0) { throw 'Day36 timing analysis failed.' }
    python -m unittest .\test_timing_grid.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Day36 timing-grid tests failed.' }

    Push-Location (Join-Path $root 'experiments\day35')
    try {
        python -m unittest .\test_boundary_grid.py -v
        if ($LASTEXITCODE -ne 0) { throw 'Day35 proof-budget regression failed.' }
    }
    finally { Pop-Location }
    & (Join-Path $root 'conformance\Test-InterfaceConformance.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Interface conformance regression failed.' }

    $manifestFiles = Get-ChildItem -LiteralPath $here -File -Recurse |
        Where-Object { $_.Name -ne 'study-manifest.json' -and $_.FullName -notmatch '__pycache__' } |
        Sort-Object FullName |
        ForEach-Object {
            [pscustomobject]@{
                path = $_.FullName.Substring($here.Length + 1).Replace('\', '/')
                sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            }
        }
    [ordered]@{
        study = 'RDINP Day36 deterministic proof timing composition'
        generatedOn = (Get-Date).ToString('yyyy-MM-dd')
        files = @($manifestFiles)
    } | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath '.\study-manifest.json' -Encoding utf8NoBOM
    Write-Output 'Day36 passed: 6,912/6,912 equality admissions, 6,912/6,912 deadline-minus-one rejections, 6,912/6,912 B+1 assumption rejections, 9/9 study tests, Day35 9/9 and conformance 57/57.'
}
finally { Pop-Location }
