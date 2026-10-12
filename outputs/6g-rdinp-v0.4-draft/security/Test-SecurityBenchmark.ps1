$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$node = 'C:\Users\16043\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe'

Push-Location $here
try {
    & $node .\test_crypto.js
    if ($LASTEXITCODE -ne 0) { throw 'Security unit tests failed.' }

    & $node .\generate_vectors.js
    if ($LASTEXITCODE -ne 0) { throw 'Real signature vector generation failed.' }

    $schema = Join-Path $here 'security-envelope.schema.json'
    $vectors = (Get-Content -Raw -LiteralPath (Join-Path $here 'vectors\real-signature-vectors.json') | ConvertFrom-Json).vectors
    foreach ($vector in $vectors) {
        if (-not (($vector.envelope | ConvertTo-Json -Depth 20) | Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue)) {
            throw "Security envelope failed Schema validation: $($vector.caseId)"
        }
    }
    Write-Output "Security envelope Schema passed: $($vectors.Count)/$($vectors.Count)"

    python .\validate_vectors.py
    if ($LASTEXITCODE -ne 0) { throw 'Public vector verification metadata failed.' }

    & $node .\benchmark_security.js
    if ($LASTEXITCODE -ne 0) { throw 'Security benchmark failed.' }

    python .\analyze_security_benchmark.py
    if ($LASTEXITCODE -ne 0) { throw 'Security analysis failed.' }
}
finally {
    Pop-Location
}

Write-Output 'RDINP Day 25 real-signature benchmark passed.'
