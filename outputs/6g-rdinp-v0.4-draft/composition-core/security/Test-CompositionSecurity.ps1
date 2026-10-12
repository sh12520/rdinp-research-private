[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    node .\generate_composition_vectors.js
    if ($LASTEXITCODE -ne 0) { throw 'Composition vector generation failed.' }
    node .\validate_composition_vectors.js
    if ($LASTEXITCODE -ne 0) { throw 'Independent composition vector validation failed.' }

    $summary = Get-Content -Raw -LiteralPath .\results\security-summary.json | ConvertFrom-Json
    if (-not $summary.allVerified -or -not $summary.coseAllSingleDatagram) {
        throw 'Composition security summary is not fully valid.'
    }
    Write-Output ("cases={0}" -f $summary.cases)
    Write-Output ("security-assertions={0}" -f $summary.securityAssertions)
    Write-Output ("maximum-cose-signed-wire-bytes={0}" -f $summary.maximumCoseSignedWireBytes)
    Write-Output ("minimum-cose-headroom-bytes={0}" -f $summary.minimumCoseHeadroomBytes)
    Write-Output ("jws-datagram-violations={0}" -f $summary.jwsDatagramViolations.Count)
    Write-Output 'RDINP COMPOSITION ES256 AND WIRE-SIZE GATE: PASS'
}
finally {
    Pop-Location
}
