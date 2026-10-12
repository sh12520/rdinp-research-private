$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    python -m unittest .\test_rpc_process_cluster.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Day30 RPC process tests failed.' }
    python .\run_multiprocess_fault_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day30 multiprocess fault study failed.' }
    $summary = Get-Content -Raw -LiteralPath '.\analysis-output\study-summary.json' | ConvertFrom-Json
    if ($summary.executionCount -ne 36 -or $summary.expectedOutcomeFailureCount -ne 0 -or $summary.singleDecisionFailureCount -ne 0) {
        throw 'Day30 primary safety gates failed.'
    }
    if ($summary.actualCoordinatorCrashExitCount -ne $summary.expectedCoordinatorCrashExitCount) {
        throw 'Not every planned coordinator process crash was observed.'
    }
    Write-Output 'Day30 passed: 7 RPC tests and 36 multiprocess fault executions; timing remains diagnostic only.'
}
finally {
    Pop-Location
}
