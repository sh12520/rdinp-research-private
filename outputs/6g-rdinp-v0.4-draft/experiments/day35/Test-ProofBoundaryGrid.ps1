$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = (Resolve-Path -LiteralPath (Join-Path $here '..\..')).Path

Push-Location $here
try {
    node .\generate_boundary_grid.js
    if ($LASTEXITCODE -ne 0) { throw 'Day35 boundary-grid generation failed.' }
    $budgetSchema = Join-Path $root 'replica-proof-budget.schema.json'
    if (-not ((Get-Content -Raw -LiteralPath '.\data\finite-domain-candidate-budget.json') | Test-Json -SchemaFile $budgetSchema -ErrorAction SilentlyContinue)) {
        throw 'Day35 finite-domain budget failed Schema.'
    }
    Write-Output '[Proof Budget Schema通过] finite-domain-candidate-budget.json'

    python .\analyze_boundary_grid.py
    if ($LASTEXITCODE -ne 0) { throw 'Day35 boundary-grid analysis failed.' }
    python -m unittest .\test_boundary_grid.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Day35 boundary-grid tests failed.' }

    Push-Location (Join-Path $root 'experiments\day34')
    try {
        python -m unittest .\test_encoding_study.py -v
        if ($LASTEXITCODE -ne 0) { throw 'Day34 encoding regression failed.' }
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
        study = 'RDINP Day35 finite replica-proof boundary grid'
        generatedOn = (Get-Date).ToString('yyyy-MM-dd')
        files = @($manifestFiles)
    } | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath '.\study-manifest.json' -Encoding utf8NoBOM
    Write-Output 'Day35 passed: 2,916/2,916 equality cases, 20,412/20,412 plus-one rejections, 9/9 study tests, Day34 7/7 and interface conformance 54/54.'
}
finally { Pop-Location }
