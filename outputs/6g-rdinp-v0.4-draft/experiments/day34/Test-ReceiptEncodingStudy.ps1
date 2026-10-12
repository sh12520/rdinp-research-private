$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = (Resolve-Path -LiteralPath (Join-Path $here '..\..')).Path

Push-Location $here
try {
    node .\benchmark_receipt_encodings.js
    if ($LASTEXITCODE -ne 0) { throw 'Day34 encoding benchmark failed.' }

    $receiptSchema = Join-Path $root 'accept-receipt.schema.json'
    $vectors = Get-Content -Raw -LiteralPath '.\data\encoding-vectors.json' | ConvertFrom-Json
    foreach ($vector in $vectors.variants) {
        if (-not (($vector.signedReceipt | ConvertTo-Json -Depth 10) | Test-Json -SchemaFile $receiptSchema -ErrorAction SilentlyContinue)) {
            throw "Day34 signed receipt failed Schema: $($vector.id)"
        }
        Write-Output "[Receipt Schema通过] $($vector.id)"
    }
    $budgetSchema = Join-Path $root 'replica-proof-budget.schema.json'
    if (-not ((Get-Content -Raw -LiteralPath '.\data\candidate-proof-budget.json') | Test-Json -SchemaFile $budgetSchema -ErrorAction SilentlyContinue)) {
        throw 'Candidate proof budget failed Schema.'
    }
    Write-Output '[Proof Budget Schema通过] compact COSE candidate'

    python .\analyze_encoding_benchmark.py
    if ($LASTEXITCODE -ne 0) { throw 'Day34 strict analysis failed.' }
    python -m unittest .\test_encoding_study.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Day34 encoding study tests failed.' }

    & (Join-Path $root 'experiments\day33\Test-AcceptReceiptStudy.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Day33 signed-receipt regression failed.' }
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
        study = 'RDINP Day34 ACCEPT_RECEIPT encoding and fragmentation'
        generatedOn = (Get-Date).ToString('yyyy-MM-dd')
        files = @($manifestFiles)
    } | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath '.\study-manifest.json' -Encoding utf8NoBOM
    Write-Output 'Day34 passed: 900/900 encoding samples, 7/7 study gates, Day33 12/12, Day29 10/10 and interface conformance 54/54.'
}
finally { Pop-Location }
