$ErrorActionPreference = 'Stop'
$referenceDir = (Resolve-Path $PSScriptRoot).Path
$schemaPath = (Resolve-Path (Join-Path $PSScriptRoot '..\6g-rdinp-v0.3.schema.json')).Path

Push-Location $referenceDir
try {
    python -m unittest -v test_reference.py
    if ($LASTEXITCODE -ne 0) { throw 'Python unit tests failed.' }

    python demo.py
    if ($LASTEXITCODE -ne 0) { throw 'Reference demo failed.' }

    foreach ($name in @('propose', 'offer', 'commit', 'commit_ack', 'abort_request', 'terminate')) {
        $path = Join-Path $referenceDir "demo-output\$name.json"
        $valid = (Get-Content -Raw -LiteralPath $path) | Test-Json -SchemaFile $schemaPath -ErrorAction SilentlyContinue
        if (-not $valid) { throw "Schema validation failed for demo-output/$name.json" }
        Write-Output "[Schema通过] $name.json"
    }
}
finally {
    Pop-Location
}

Write-Output 'Reference implementation regression passed.'
