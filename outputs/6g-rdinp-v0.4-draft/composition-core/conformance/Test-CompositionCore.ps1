[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

$profileSchema = Join-Path $root 'rdinp-composition-profile.schema.json'
$messageSchema = Join-Path $root 'rdinp-composition-message.schema.json'
$terminalSchema = Join-Path $root 'rdinp-terminal-record.schema.json'
$a2aSchema = Join-Path $root 'a2a-composition-extension.schema.json'
$clockSchema = Join-Path $root 'clock-sync/bounded-clock-certificate.schema.json'

$jsonFiles = Get-ChildItem -Path $root -Recurse -File -Filter '*.json'
foreach ($file in $jsonFiles) {
    $null = Get-Content -Raw -LiteralPath $file.FullName | ConvertFrom-Json
}

$checks = @(
    @{ Example = 'profile-b2.json'; Schema = $profileSchema },
    @{ Example = 'intent-request.json'; Schema = $messageSchema },
    @{ Example = 'intent-offer.json'; Schema = $messageSchema },
    @{ Example = 'intent-rejected.json'; Schema = $messageSchema },
    @{ Example = 'commit-request.json'; Schema = $messageSchema },
    @{ Example = 'commit-receipt.json'; Schema = $messageSchema },
    @{ Example = 'terminal-committed.json'; Schema = $terminalSchema },
    @{ Example = 'terminal-assumption-exceeded.json'; Schema = $terminalSchema },
    @{ Example = 'terminal-recovery-required.json'; Schema = $terminalSchema }
    @{ Example = 'a2a-assumption-exceeded-extension.json'; Schema = $a2aSchema }
)

$clockChecks = @(
    'clock-certificate-valid.json',
    'clock-certificate-offset-rejected.json'
)

foreach ($check in $checks) {
    $path = Join-Path (Join-Path $root 'examples') $check.Example
    $valid = Get-Content -Raw -LiteralPath $path | Test-Json -SchemaFile $check.Schema
    if (-not $valid) {
        throw "Schema validation failed: $($check.Example)"
    }
}
foreach ($name in $clockChecks) {
    $path = Join-Path (Join-Path $root 'clock-sync/examples') $name
    $valid = Get-Content -Raw -LiteralPath $path | Test-Json -SchemaFile $clockSchema
    if (-not $valid) { throw "Clock Schema validation failed: $name" }
}

# Closed-object negative check: an undeclared top-level field must be rejected.
$negative = Get-Content -Raw -LiteralPath (Join-Path $root 'examples/profile-b2.json') | ConvertFrom-Json
$negative | Add-Member -NotePropertyName undeclaredField -NotePropertyValue 'must-fail'
$negativeValid = $false
try {
    $negativeValid = $negative | ConvertTo-Json -Depth 20 | Test-Json -SchemaFile $profileSchema -ErrorAction Stop
}
catch {
    $negativeValid = $false
}
if ($negativeValid) {
    throw 'Closed-object negative vector was accepted'
}

# Semantic-mapping negative check: assumption-bound failure is not an A2A rejection.
$badA2a = Get-Content -Raw -LiteralPath (Join-Path $root 'examples/a2a-assumption-exceeded-extension.json') | ConvertFrom-Json
$badA2a.mappedA2aState = 'REJECTED'
$badA2aValid = $false
try {
    $badA2aValid = $badA2a | ConvertTo-Json -Depth 20 | Test-Json -SchemaFile $a2aSchema -ErrorAction Stop
}
catch {
    $badA2aValid = $false
}
if ($badA2aValid) {
    throw 'ASSUMPTION_BOUND_EXCEEDED was incorrectly accepted as A2A REJECTED'
}

& python (Join-Path $PSScriptRoot 'test_composition_semantics.py')
if ($LASTEXITCODE -ne 0) {
    throw "Semantic conformance failed with exit code $LASTEXITCODE"
}
& python (Join-Path $root 'clock-sync/test_clock_bound.py')
if ($LASTEXITCODE -ne 0) {
    throw "Clock-bound conformance failed with exit code $LASTEXITCODE"
}
& python (Join-Path $root 'interop/test_cross_runtime.py')
if ($LASTEXITCODE -ne 0) {
    throw "Cross-runtime interoperability failed with exit code $LASTEXITCODE"
}

Write-Output ("schema-json-files={0}" -f $jsonFiles.Count)
Write-Output ("positive-schema-vectors={0}" -f ($checks.Count + $clockChecks.Count))
Write-Output 'negative-schema-vectors=2'
Write-Output 'RDINP COMPOSITION CORE V0.4 CONFORMANCE: PASS'
