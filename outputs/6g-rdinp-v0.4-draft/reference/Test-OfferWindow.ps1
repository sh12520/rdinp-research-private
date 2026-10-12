$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here
python (Join-Path $here 'generate_offer_examples.py')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m unittest discover -s $here -p 'test_offer_window.py' -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$offerSchema = Join-Path $root 'negotiation-offer.schema.json'
$receiptSchema = Join-Path $root 'negotiation-offer-receipt.schema.json'
$examples = Join-Path $root 'negotiation-examples'
if (-not ((Get-Content -Raw (Join-Path $examples 'offer-valid.json')) | Test-Json -SchemaFile $offerSchema -ErrorAction SilentlyContinue)) {
    throw 'Valid OFFER failed negotiation-offer schema.'
}
if (-not ((Get-Content -Raw (Join-Path $examples 'offer-receipt-valid.json')) | Test-Json -SchemaFile $receiptSchema -ErrorAction SilentlyContinue)) {
    throw 'Valid OFFER receipt failed schema.'
}
if ((Get-Content -Raw (Join-Path $examples 'offer-invalid-missing-derivation.json')) | Test-Json -SchemaFile $offerSchema -ErrorAction SilentlyContinue) {
    throw 'OFFER without remainingPathBound was accepted.'
}
Write-Output 'RDINP V0.4 OFFER window regression passed.'
