$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$schema = Join-Path $here '..\profile-control.schema.json'
Push-Location $here
try {
    python -m unittest -v test_profile_lifecycle.py
    if ($LASTEXITCODE -ne 0) { throw 'Profile lifecycle unit tests failed.' }
    python run_lifecycle_scenarios.py
    if ($LASTEXITCODE -ne 0) { throw 'Profile lifecycle scenarios failed.' }
    foreach ($name in @('profile_update', 'profile_revoke', 'profile_ack')) {
        $path = Join-Path $here "scenario-output\$name.json"
        if (-not ((Get-Content -Raw $path) | Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue)) {
            throw "Schema validation failed for $name.json"
        }
        Write-Output "[Schema passed] $name.json"
    }
    $updateJson = Get-Content -Raw (Join-Path $here 'scenario-output\profile_update.json')
    $wrongRole = $updateJson | ConvertFrom-Json -DateKind String
    $wrongRole.sender.role = 'PROFILE_CONSUMER'
    if (($wrongRole | ConvertTo-Json -Depth 100) | Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue) {
        throw 'Schema accepted PROFILE_UPDATE from PROFILE_CONSUMER.'
    }
    $invalidAssurance = $updateJson.Replace('LOWER_LAYER_DETERMINISTIC', 'EMPIRICAL_PROBABILISTIC')
    if ($invalidAssurance | Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue) {
        throw 'Schema accepted empirical evidence with deterministic eligibility.'
    }
    Write-Output '[Schema negative tests passed] role and assurance conflicts rejected.'
}
finally {
    Pop-Location
}
Write-Output 'RDINP V0.4 draft profile lifecycle regression passed.'
