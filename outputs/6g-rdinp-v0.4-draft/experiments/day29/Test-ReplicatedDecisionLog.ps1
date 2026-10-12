$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$reference = Join-Path $here '..\..\reference'
$schema = Join-Path $here '..\..\replicated-decision-record.schema.json'
Push-Location $here
try {
    python -m unittest discover -s $reference -p 'test_replicated_decision_log.py' -v
    if ($LASTEXITCODE -ne 0) { throw 'Day29 replicated decision-log tests failed.' }
    python .\run_replication_matrix.py
    if ($LASTEXITCODE -ne 0) { throw 'Day29 fault matrix failed.' }
    if (-not ((Get-Content -Raw -LiteralPath '.\data\valid-replicated-decision-record.json') | Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue)) {
        throw 'Valid replicated decision record failed schema validation.'
    }
    Write-Output '[Replicated record Schema正向通过] valid-replicated-decision-record.json'
    if ((Get-Content -Raw -LiteralPath '.\data\invalid-single-accept-record.json') | Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue) {
        throw 'A one-accept record was incorrectly accepted as CHOSEN.'
    }
    Write-Output '[Replicated record Schema负向通过] invalid-single-accept-record.json'
}
finally {
    Pop-Location
}
