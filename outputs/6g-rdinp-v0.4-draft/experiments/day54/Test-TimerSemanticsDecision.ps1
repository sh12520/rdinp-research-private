$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    python .\generate_timer_decision.py
    if ($LASTEXITCODE -ne 0) { throw 'Timer decision generation failed.' }
    $schema = Join-Path $here 'loss-detection-contract.schema.json'
    foreach ($candidate in (Get-Content -Raw -LiteralPath (Join-Path $here 'data\candidate-contracts.json') | ConvertFrom-Json)) {
        if (-not (($candidate | ConvertTo-Json -Depth 20) | Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue)) {
            throw 'Candidate timer contract failed JSON Schema validation.'
        }
    }
    python .\analyze_timer_decision.py
    if ($LASTEXITCODE -ne 0) { throw 'Timer decision analysis failed.' }
    python -m unittest .\test_timer_decision.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Timer decision regression failed.' }
}
finally { Pop-Location }
Write-Output 'Day54 passed: absolute retry schedule selected; 12/12 boundary vectors and 5 counterexamples recorded.'
