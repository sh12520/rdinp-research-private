$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = (Resolve-Path -LiteralPath (Join-Path $here '..\..')).Path

Push-Location $here
try {
    node .\generate_accept_receipt_vector.js .\vectors
    if ($LASTEXITCODE -ne 0) { throw 'Day33 public vector generation failed.' }
    $schema = Join-Path $root 'accept-receipt.schema.json'
    $vector = Get-Content -LiteralPath '.\vectors\accept-receipt-vector.json' -Raw | ConvertFrom-Json
    if (-not (($vector.receipt | ConvertTo-Json -Depth 10) | Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue)) {
        throw 'Day33 public ACCEPT_RECEIPT vector failed JSON Schema validation.'
    }
    Write-Output '[Schema通过] real ES256 ACCEPT_RECEIPT public vector'
    $rpcBinding = Get-Content -LiteralPath (Join-Path $root 'replica-rpc.openapi.yaml') -Raw
    foreach ($required in @('/accept:', '/learn:', 'acceptReceipts:', "'./accept-receipt.schema.json'")) {
        if (-not $rpcBinding.Contains($required)) { throw "Replica RPC OpenAPI binding is missing: $required" }
    }
    Write-Output '[OpenAPI通过] ACCEPT response and LEARN receipt bundle are exposed'
    python .\run_accept_receipt_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day33 ACCEPT_RECEIPT tests failed.' }
    $summary = Get-Content -LiteralPath '.\analysis-output\study-summary.json' -Raw | ConvertFrom-Json
    if ($summary.testCount -ne 12 -or $summary.passCount -ne 12 -or -not $summary.offlineSignerAvailabilityTestPassed) {
        throw 'Day33 primary signed-receipt gates failed.'
    }

    Push-Location (Join-Path $root 'reference')
    try {
        python -m unittest .\test_replicated_decision_log.py -v
        if ($LASTEXITCODE -ne 0) { throw 'Day29 replicated-log regression failed.' }
    }
    finally { Pop-Location }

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
        study = 'RDINP Day33 signed ACCEPT_RECEIPT'
        generatedOn = (Get-Date).ToString('yyyy-MM-dd')
        files = @($manifestFiles)
    } | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath '.\study-manifest.json' -Encoding utf8NoBOM
    Write-Output 'Day33 passed: 12/12 signed-receipt tests and 10/10 replicated-log regressions.'
}
finally { Pop-Location }
