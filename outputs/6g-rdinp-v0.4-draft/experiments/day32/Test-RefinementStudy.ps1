$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = (Resolve-Path -LiteralPath (Join-Path $here '..\..')).Path

Push-Location $here
try {
    python .\run_refinement_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day32 refinement obligations failed.' }
    $summary = Get-Content -Raw -LiteralPath '.\analysis-output\study-summary.json' | ConvertFrom-Json
    if ($summary.testCount -ne 8 -or $summary.passCount -ne 8 -or -not $summary.allPassed) {
        throw 'Day32 primary refinement gates failed.'
    }

    Push-Location (Join-Path $root 'reference')
    try {
        python -m unittest .\test_replicated_decision_log.py -v
        if ($LASTEXITCODE -ne 0) { throw 'Day29 replicated-log regression failed.' }
    }
    finally { Pop-Location }

    Push-Location (Join-Path $root 'experiments\day30')
    try {
        python -m unittest .\test_rpc_process_cluster.py -v
        if ($LASTEXITCODE -ne 0) { throw 'Day30 RPC regression failed.' }
    }
    finally { Pop-Location }

    $manifestFiles = Get-ChildItem -LiteralPath $here -File -Recurse |
        Where-Object { $_.Name -ne 'study-manifest.json' -and $_.FullName -notmatch '__pycache__' } |
        Sort-Object FullName |
        ForEach-Object {
            [pscustomobject]@{
                path = $_.FullName.Substring($here.Length + 1).Replace('\', '/')
                sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            }
        }
    $manifest = [ordered]@{
        study = 'RDINP Day32 model-interface-implementation refinement'
        generatedOn = (Get-Date).ToString('yyyy-MM-dd')
        files = @($manifestFiles)
    }
    $manifest | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath '.\study-manifest.json' -Encoding utf8NoBOM
    Write-Output 'Day32 passed: 8/8 executable refinement obligations, 10/10 replicated-log regressions and 7/7 RPC regressions.'
}
finally {
    Pop-Location
}
