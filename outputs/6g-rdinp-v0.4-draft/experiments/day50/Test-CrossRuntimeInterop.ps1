$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    node --test .\independent-client\test_rdinp_client.mjs
    if ($LASTEXITCODE -ne 0) { throw 'Independent Node client unit tests failed.' }
    node .\independent-client\generate_vectors.mjs
    if ($LASTEXITCODE -ne 0) { throw 'Independent client vector generation failed.' }
    python .\run_reference_oracle.py
    if ($LASTEXITCODE -ne 0) { throw 'Python reference oracle failed.' }
    node .\verify_signature_vectors.cjs
    if ($LASTEXITCODE -ne 0) { throw 'Server-side signature verification failed.' }
    node .\independent-client\verify_responses.mjs
    if ($LASTEXITCODE -ne 0) { throw 'Independent client response verification failed.' }
    python .\analyze_cross_runtime_interop.py
    if ($LASTEXITCODE -ne 0) { throw 'Cross-runtime analysis failed.' }
    python -m unittest .\test_cross_runtime_interop.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Cross-runtime regression tests failed.' }
}
finally { Pop-Location }
Write-Output 'Day50 passed: 432 exact timing responses, 18 signature decisions, 6 resource operations and 8 error routes.'
