$ErrorActionPreference='Stop'
$here=Split-Path -Parent $MyInvocation.MyCommand.Path
$root=(Resolve-Path (Join-Path $here '..\..')).Path
Push-Location $here
try {
    python .\run_resource_commit_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day44 multi-resource commit study failed.' }
    python .\analyze_resource_commit_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day44 analysis failed.' }

    $schema=Join-Path $root 'multi-resource-terminal-evidence.schema.json'
    if (-not ((Get-Content -Raw '.\data\representative-terminal-evidence.json') | Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue)) {
        throw 'Day44 terminal evidence failed Schema validation.'
    }
    $binding=Get-Content -Raw (Join-Path $root 'multi-resource-terminal.openapi.yaml')
    foreach ($required in @('/resource-transactions/{transactionId}/terminal-evidence:', "'./multi-resource-terminal-evidence.schema.json'")) {
        if (-not $binding.Contains($required)) { throw "Day44 OpenAPI missing $required" }
    }
    Write-Output '[Multi-resource terminal Schema/OpenAPI通过] decision and two participant states'

    python -m unittest .\test_resource_commit_study.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Day44 tests failed.' }
    Push-Location (Join-Path $root 'experiments\day43')
    try {
        python -m unittest .\test_agent_fault_study.py -v
        if ($LASTEXITCODE -ne 0) { throw 'Day43 regression failed.' }
    } finally { Pop-Location }
    & (Join-Path $root 'conformance\Test-InterfaceConformance.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Conformance failed.' }

    $files=Get-ChildItem $here -File -Recurse | Where-Object { $_.Name -ne 'study-manifest.json' -and $_.FullName -notmatch '__pycache__' } | Sort-Object FullName | ForEach-Object {
        [pscustomobject]@{path=$_.FullName.Substring($here.Length+1).Replace('\','/');sha256=(Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()}
    }
    [ordered]@{study='RDINP Day44 negotiation-to-two-resource atomic commit';generatedOn=(Get-Date).ToString('yyyy-MM-dd');files=@($files)} | ConvertTo-Json -Depth 5 | Set-Content '.\study-manifest.json' -Encoding utf8NoBOM
    Write-Output 'Day44 passed: 4 transitions x 10 faults x 3 repeats = 120/120; 10/10 tests, Day43 10/10 and conformance 81/81.'
} finally { Pop-Location }
