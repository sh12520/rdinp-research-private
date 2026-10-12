$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    python -m unittest -v test_burst_calibration.py
    if ($LASTEXITCODE -ne 0) { throw 'Day-12 unit tests failed.' }
    python run_burst_calibration.py
    if ($LASTEXITCODE -ne 0) { throw 'Day-12 burst calibration study failed.' }
    $schema = Join-Path $here 'profile-calibration.schema.json'
    $example = Join-Path $here 'profile-calibration.example.json'
    $exampleJson = Get-Content -Raw $example
    if (-not ($exampleJson | Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue)) {
        throw 'Calibration profile example failed schema validation.'
    }
    Write-Output 'Calibration profile example passed schema validation.'
    $invalidEmpirical = $exampleJson.Replace('"eligibleForDeterministicAdmission": false', '"eligibleForDeterministicAdmission": true')
    if ($invalidEmpirical | Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue) {
        throw 'Schema accepted an empirical profile as deterministic-eligible.'
    }
    $missingContract = $invalidEmpirical.Replace('EMPIRICAL_PROBABILISTIC', 'LOWER_LAYER_DETERMINISTIC')
    if ($missingContract | Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue) {
        throw 'Schema accepted deterministic assurance without a lower-layer contract.'
    }
    Write-Output 'Calibration profile negative assurance tests passed.'
}
finally {
    Pop-Location
}
