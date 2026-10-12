$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    python .\generate_timer_refinement.py
    if ($LASTEXITCODE -ne 0) { throw 'Timer refinement vector generation failed.' }
    python .\run_formal_study.py
    if ($LASTEXITCODE -ne 0) { throw 'TLC timer refinement study failed.' }
    $schema = Join-Path $here 'timer-execution-contract.schema.json'
    $candidate = Join-Path $here 'data\candidate-execution-contract.json'
    if (-not ((Get-Content -Raw -LiteralPath $candidate) | Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue)) {
        throw 'Research timer execution contract failed JSON Schema validation.'
    }
    python .\analyze_timer_refinement.py
    if ($LASTEXITCODE -ne 0) { throw 'Timer refinement analysis failed.' }
    python -m unittest .\test_timer_refinement.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Timer refinement regression failed.' }
}
finally { Pop-Location }
Write-Output 'Day56 passed: 4 positive TLC models, 3 targeted counterexamples and 432 formula boundaries.'
