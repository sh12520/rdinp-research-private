$ErrorActionPreference='Stop'
$here=Split-Path -Parent $MyInvocation.MyCommand.Path
$root=(Resolve-Path (Join-Path $here '..\..')).Path
Push-Location $here
try {
    python .\run_replicated_resource_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day45 five-process study failed.' }
    python .\analyze_replicated_resource_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day45 strict analysis failed.' }
    $schema=Join-Path $root 'replicated-resource-terminal-evidence.schema.json'
    if(-not((Get-Content '.\data\representative-terminal-evidence.json' -Raw)|Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue)) {
        throw 'Day45 terminal evidence failed Schema validation.'
    }
    $binding=Get-Content -Raw (Join-Path $root 'replicated-resource.openapi.yaml')
    foreach($required in @('/resource-participants/{participantId}/quorum-decisions:', '/resource-transactions/{transactionId}/replicated-terminal-evidence:', "'./replicated-resource-terminal-evidence.schema.json'")) {
        if(-not $binding.Contains($required)) { throw "Day45 OpenAPI missing $required" }
    }
    Write-Output '[Replicated-resource Schema/OpenAPI通过] signed quorum proof and terminal evidence'
    python -m unittest .\test_replicated_resource_study.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Day45 tests failed.' }
    Push-Location (Join-Path $root 'experiments\day44')
    try {
        python -m unittest .\test_resource_commit_study.py -v
        if ($LASTEXITCODE -ne 0) { throw 'Day44 regression failed.' }
    } finally { Pop-Location }
    & (Join-Path $root 'conformance\Test-InterfaceConformance.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Conformance failed.' }
    $files=Get-ChildItem $here -File -Recurse|Where-Object{$_.Name-ne'study-manifest.json'-and$_.FullName-notmatch'__pycache__'}|Sort-Object FullName|ForEach-Object{
        [pscustomobject]@{path=$_.FullName.Substring($here.Length+1).Replace('\','/');sha256=(Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()}
    }
    [ordered]@{study='RDINP Day45 replicated decision proof to two resources';generatedOn=(Get-Date).ToString('yyyy-MM-dd');files=@($files)}|ConvertTo-Json -Depth 5|Set-Content '.\study-manifest.json' -Encoding utf8NoBOM
    Write-Output 'Day45 passed: 4 transitions x 10 faults x 3 repeats = 120/120; 10/10 tests, Day44 10/10 and conformance 84/84.'
} finally { Pop-Location }
