$ErrorActionPreference = 'Stop'

$runner = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'Run-DistributedTLC.ps1')).Path
$shellPath = (Get-Process -Id $PID).Path
$resultDir = Join-Path $PSScriptRoot 'results'
$logDir = Join-Path $resultDir 'tlc'
[void](New-Item -ItemType Directory -Path $logDir -Force)

$cases = @(
    [pscustomobject]@{ Name='safe-all-prepared'; Config='RDINP_DBC2PC.cfg'; Class='positive'; ExpectedExit=0; ExpectedText='No error has been found'; ExpectedProperty='all safety invariants + EventuallyTerminal' },
    [pscustomobject]@{ Name='safe-participant-no'; Config='RDINP_DBC2PC_abort.cfg'; Class='positive'; ExpectedExit=0; ExpectedText='No error has been found'; ExpectedProperty='all safety invariants + EventuallyTerminal' },
    [pscustomobject]@{ Name='safe-one-replica-down'; Config='RDINP_DBC2PC_one_down.cfg'; Class='positive'; ExpectedExit=0; ExpectedText='No error has been found'; ExpectedProperty='all safety invariants + EventuallyTerminal' },
    [pscustomobject]@{ Name='unsafe-carry-forward'; Config='RDINP_DBC2PC_unsafe_carry_forward.cfg'; Class='negative-safety'; ExpectedExit=12; ExpectedText='Invariant CarryForward is violated'; ExpectedProperty='CarryForward' },
    [pscustomobject]@{ Name='unsafe-commit-validity'; Config='RDINP_DBC2PC_unsafe_commit_validity.cfg'; Class='negative-safety'; ExpectedExit=12; ExpectedText='Invariant CommitValidity is violated'; ExpectedProperty='CommitValidity' },
    [pscustomobject]@{ Name='unsafe-local-timeout-abort'; Config='RDINP_DBC2PC_unsafe_local_abort.cfg'; Class='negative-safety'; ExpectedExit=12; ExpectedText='Invariant NoUnilateralAbort is violated'; ExpectedProperty='NoUnilateralAbort' },
    [pscustomobject]@{ Name='unsafe-stale-epoch-accept'; Config='RDINP_DBC2PC_unsafe_stale_accept.cfg'; Class='negative-safety'; ExpectedExit=12; ExpectedText='Invariant EpochFencing is violated'; ExpectedProperty='EpochFencing' },
    [pscustomobject]@{ Name='no-quorum-liveness-boundary'; Config='RDINP_DBC2PC_no_quorum.cfg'; Class='negative-liveness'; ExpectedExit=13; ExpectedText='Temporal properties were violated'; ExpectedProperty='EventuallyTerminal' }
)

$failed = 0
$records = @()
foreach ($case in $cases) {
    [string]$output = (& $shellPath -NoProfile -File $runner -Config $case.Config 2>&1 | Out-String)
    $actualExit = $LASTEXITCODE
    $logPath = Join-Path $logDir ($case.Name + '.log')
    [System.IO.File]::WriteAllText($logPath, $output, [System.Text.UTF8Encoding]::new($false))

    $generated = $null
    $distinct = $null
    $depth = $null
    $matches = [regex]::Matches($output, '(?m)^([0-9,]+) states generated, ([0-9,]+) distinct states found')
    if ($matches.Count -gt 0) {
        $last = $matches[$matches.Count - 1]
        $generated = [int64](($last.Groups[1].Value) -replace ',', '')
        $distinct = [int64](($last.Groups[2].Value) -replace ',', '')
    }
    $depthMatch = [regex]::Match($output, 'depth of the complete state graph search is ([0-9]+)')
    if ($depthMatch.Success) {
        $depth = [int]$depthMatch.Groups[1].Value
    }

    $passed = ($actualExit -eq $case.ExpectedExit) -and $output.Contains($case.ExpectedText)
    if (-not $passed) { $failed++ }
    $records += [pscustomobject]@{
        name = $case.Name
        config = $case.Config
        class = $case.Class
        expected_property = $case.ExpectedProperty
        expected_exit = $case.ExpectedExit
        actual_exit = $actualExit
        expected_text = $case.ExpectedText
        verdict = if ($passed) { 'PASS' } else { 'FAIL' }
        generated_states = $generated
        distinct_states = $distinct
        graph_depth = $depth
        complete_state_space = ($case.Class -eq 'positive') -or ($case.Class -eq 'negative-liveness')
        log = ('tlc/' + $case.Name + '.log')
    }

    if ($passed) {
        Write-Output "[通过] $($case.Name)：$($case.ExpectedProperty)"
    }
    else {
        Write-Output "[失败] $($case.Name)：exit=$actualExit，期望=$($case.ExpectedExit)；未匹配 $($case.ExpectedText)"
    }
}

$positive = @($records | Where-Object { $_.class -eq 'positive' })
$negativeSafety = @($records | Where-Object { $_.class -eq 'negative-safety' })
$negativeLiveness = @($records | Where-Object { $_.class -eq 'negative-liveness' })
$summary = [ordered]@{
    generated_at = (Get-Date).ToString('o')
    tool = 'TLC 2.17 / tla2tools 1.7.2'
    model = 'RDINP_DBC2PC.tla'
    finite_domain = [ordered]@{ participants=2; replicas=3; quorum=2; recovery_logical_phases=5 }
    overall_verdict = if ($failed -eq 0) { 'PASS' } else { 'FAIL' }
    case_count = $records.Count
    positive_passed = @($positive | Where-Object verdict -eq 'PASS').Count
    negative_safety_counterexamples_detected = @($negativeSafety | Where-Object verdict -eq 'PASS').Count
    negative_liveness_counterexamples_detected = @($negativeLiveness | Where-Object verdict -eq 'PASS').Count
    cases = $records
    interpretation_boundary = 'Finite-state exhaustive model checking under declared constants and weak fairness; not a wall-clock WCET proof, probabilistic estimate, Byzantine proof, or proof for arbitrary partitions.'
}
$summaryPath = Join-Path $resultDir 'formal-summary.json'
[System.IO.File]::WriteAllText($summaryPath, ($summary | ConvertTo-Json -Depth 8), [System.Text.UTF8Encoding]::new($false))

$manifestEntries = Get-ChildItem -LiteralPath $PSScriptRoot -File -Recurse |
    Where-Object { $_.FullName -ne (Join-Path $resultDir 'study-manifest.json') } |
    Sort-Object FullName |
    ForEach-Object {
        [pscustomobject]@{
            path = $_.FullName.Substring($PSScriptRoot.Length + 1).Replace('\', '/')
            sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        }
    }
$manifest = [ordered]@{
    study = 'RDINP Day31 distributed formal verification'
    generated_on = (Get-Date).ToString('yyyy-MM-dd')
    files = @($manifestEntries)
}
$manifestPath = Join-Path $resultDir 'study-manifest.json'
[System.IO.File]::WriteAllText($manifestPath, ($manifest | ConvertTo-Json -Depth 5), [System.Text.UTF8Encoding]::new($false))

if ($failed -gt 0) {
    throw "分布式形式模型回归有 $failed 项不符合预期。"
}

Write-Output '分布式形式模型回归全部符合预期：3个正向配置通过，4个安全缺陷与1个活性边界均产生指定反例。'
Write-Output "机器可读汇总：$summaryPath"
Write-Output "证据清单：$manifestPath"
