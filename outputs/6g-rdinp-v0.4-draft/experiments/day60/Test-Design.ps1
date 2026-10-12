param([string]$ReferenceOutput = '')
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = if (Get-Command python -ErrorAction SilentlyContinue) { 'python' } else { 'python3' }

Push-Location $Here
try {
    & $Python -m py_compile '.\composition_oracle.py' '.\composition_runtime.py' '.\build_matrix_plan.py' '.\run_reference_matrix.py' '.\test_day60_design.py' '.\test_day60_runtime.py'
    if ($LASTEXITCODE -ne 0) { throw 'Python compile gate failed' }

    & $Python '.\test_day60_design.py'
    if ($LASTEXITCODE -ne 0) { throw 'Day60 design regression failed' }

    & $Python '.\test_day60_runtime.py'
    if ($LASTEXITCODE -ne 0) { throw 'Day60 reference runtime regression failed' }

    & $Python '.\build_matrix_plan.py' '--output-dir' '.'
    if ($LASTEXITCODE -ne 0) { throw 'Day60 matrix generation failed' }

    $Rows = (Import-Csv '.\matrix-plan.tsv' -Delimiter "`t").Count
    if ($Rows -ne 72) { throw "Expected 72 TSV rows; found $Rows" }

    $Plan = Get-Content '.\matrix-plan.json' -Raw | ConvertFrom-Json
    if (-not $Plan.valid) { throw 'Generated matrix plan is not valid' }
    if ($Plan.summary.expectedTrials -ne 72) { throw 'JSON expectedTrials mismatch' }
    if ($Plan.summary.expectedAggregatePcapRecords -ne 648) {
        throw 'JSON expectedAggregatePcapRecords mismatch'
    }

    if (-not $ReferenceOutput) {
        $ReferenceOutput = Join-Path $Here ('reference-output-' + [guid]::NewGuid().ToString('N'))
    }
    if (Test-Path $ReferenceOutput) {
        throw 'Refusing to overwrite existing reference evidence'
    }
    New-Item -ItemType Directory -Path $ReferenceOutput | Out-Null
    & $Python '.\run_reference_matrix.py' '--output-dir' $ReferenceOutput
    if ($LASTEXITCODE -ne 0) { throw 'Day60 reference matrix execution failed' }
    $Reference = Get-Content (Join-Path $ReferenceOutput 'reference-results.json') -Raw | ConvertFrom-Json
    if (-not $Reference.valid -or $Reference.validTrials -ne 72) {
        throw 'Day60 reference matrix did not pass 72/72'
    }
    if ($Reference.observedAggregatePcapRecords -ne 648) {
        throw 'Day60 reference aggregate PCAP oracle mismatch'
    }
    Write-Host 'DAY60 COMPOSITION PHASE B1 REFERENCE RUNTIME: PASS'
}
finally {
    Pop-Location
}
