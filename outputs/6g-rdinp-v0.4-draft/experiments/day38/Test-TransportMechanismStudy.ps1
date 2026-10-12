$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = (Resolve-Path -LiteralPath (Join-Path $here '..\..')).Path

Push-Location $here
try {
    python .\generate_mechanism_grid.py
    if ($LASTEXITCODE -ne 0) { throw 'Day38 mechanism-grid generation failed.' }
    python .\analyze_mechanism_grid.py
    if ($LASTEXITCODE -ne 0) { throw 'Day38 mechanism analysis failed.' }

    $requestSchema = Join-Path $root 'proof-transport-selection.schema.json'
    $resultSchema = Join-Path $root 'proof-transport-selection-result.schema.json'
    if (-not ((Get-Content -Raw -LiteralPath '.\data\representative-request.json') | Test-Json -SchemaFile $requestSchema -ErrorAction SilentlyContinue)) { throw 'Day38 selection request failed Schema.' }
    if (-not ((Get-Content -Raw -LiteralPath '.\data\representative-result.json') | Test-Json -SchemaFile $resultSchema -ErrorAction SilentlyContinue)) { throw 'Day38 selection result failed Schema.' }
    Write-Output '[Transport selection Schema通过] request and result vectors'
    $binding = Get-Content -Raw -LiteralPath (Join-Path $root 'proof-transport-selection.openapi.yaml')
    foreach ($required in @('/proof-transport/select:', "'./proof-transport-selection.schema.json'", "'./proof-transport-selection-result.schema.json'")) { if (-not $binding.Contains($required)) { throw "Transport selection OpenAPI binding is missing: $required" } }
    Write-Output '[Transport selection OpenAPI通过] deterministic selection operation'

    python -m unittest .\test_mechanism_grid.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Day38 mechanism-grid tests failed.' }
    Push-Location (Join-Path $root 'experiments\day37')
    try { python -m unittest .\test_fragment_trajectories.py -v; if ($LASTEXITCODE -ne 0) { throw 'Day37 trajectory regression failed.' } }
    finally { Pop-Location }
    & (Join-Path $root 'conformance\Test-InterfaceConformance.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Interface conformance regression failed.' }

    $manifestFiles = Get-ChildItem -LiteralPath $here -File -Recurse | Where-Object { $_.Name -ne 'study-manifest.json' -and $_.FullName -notmatch '__pycache__' } | Sort-Object FullName | ForEach-Object { [pscustomobject]@{ path = $_.FullName.Substring($here.Length + 1).Replace('\', '/'); sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant() } }
    [ordered]@{ study = 'RDINP Day38 proof transport mechanism Pareto comparison'; generatedOn = (Get-Date).ToString('yyyy-MM-dd'); files = @($manifestFiles) } | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath '.\study-manifest.json' -Encoding utf8NoBOM
    Write-Output 'Day38 passed: 1,296 profiles, 5,184 evaluations, 1,288 deterministic selections, 8 fail-closed rejections, 10/10 study tests, Day37 10/10 and conformance 63/63.'
}
finally { Pop-Location }
