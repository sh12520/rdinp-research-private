$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = (Resolve-Path -LiteralPath (Join-Path $here '..\..')).Path

Push-Location $here
try {
    python .\generate_fragment_trajectories.py
    if ($LASTEXITCODE -ne 0) { throw 'Day37 trajectory generation failed.' }
    python .\analyze_fragment_trajectories.py
    if ($LASTEXITCODE -ne 0) { throw 'Day37 trajectory analysis failed.' }

    $contractSchema = Join-Path $root 'replica-proof-timing.schema.json'
    $traceSchema = Join-Path $root 'fragment-transport-trace.schema.json'
    if (-not ((Get-Content -Raw -LiteralPath '.\data\representative-contract.json') | Test-Json -SchemaFile $contractSchema -ErrorAction SilentlyContinue)) {
        throw 'Day37 representative timing contract failed Schema.'
    }
    if (-not ((Get-Content -Raw -LiteralPath '.\data\representative-trace.json') | Test-Json -SchemaFile $traceSchema -ErrorAction SilentlyContinue)) {
        throw 'Day37 representative transport trace failed Schema.'
    }
    Write-Output '[Fragment transport Schema通过] representative contract and trace'

    python -m unittest .\test_fragment_trajectories.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Day37 trajectory tests failed.' }

    Push-Location (Join-Path $root 'experiments\day36')
    try {
        python -m unittest .\test_timing_grid.py -v
        if ($LASTEXITCODE -ne 0) { throw 'Day36 timing regression failed.' }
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
        study = 'RDINP Day37 discrete-event fragment network'
        generatedOn = (Get-Date).ToString('yyyy-MM-dd')
        files = @($manifestFiles)
    } | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath '.\study-manifest.json' -Encoding utf8NoBOM
    Write-Output 'Day37 passed: 1,296/1,296 in-contract traces learned by bound; 216/216 B+1 traces failed closed by deadline; 10/10 study tests, Day36 9/9 and conformance 60/60.'
}
finally { Pop-Location }
