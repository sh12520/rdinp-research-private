$ErrorActionPreference = 'Stop'
$runner = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'Run-CombinedTLC.ps1')).Path
$shellPath = (Get-Process -Id $PID).Path

$cases = @(
    [pscustomobject]@{
        Name = '对称无线时序与Profile控制组合'
        Config = 'RDINP_TimedProfile.cfg'
        ExpectedExit = 0
        ExpectedText = 'No error has been found'
    },
    [pscustomobject]@{
        Name = '上下行不对称组合'
        Config = 'RDINP_TimedProfile_asymmetric.cfg'
        ExpectedExit = 0
        ExpectedText = 'No error has been found'
    },
    [pscustomobject]@{
        Name = '错误重绑定在途Profile'
        Config = 'RDINP_TimedProfile_unsafe_repin.cfg'
        ExpectedExit = 12
        ExpectedText = 'Invariant PinnedProfileImmutable is violated'
    },
    [pscustomobject]@{
        Name = '撤销错误取消在途COMMIT'
        Config = 'RDINP_TimedProfile_unsafe_cancel_commit.cfg'
        ExpectedExit = 12
        ExpectedText = 'Invariant InFlightCommitSurvivesRevoke is violated'
    },
    [pscustomobject]@{
        Name = '紧急撤销错误回滚已提交资源'
        Config = 'RDINP_TimedProfile_unsafe_rollback.cfg'
        ExpectedExit = 12
        ExpectedText = 'Invariant CommittedResourceNeverRolledBack is violated'
    },
    [pscustomobject]@{
        Name = '错误使用短有效期Profile准入'
        Config = 'RDINP_TimedProfile_unsafe_short_validity.cfg'
        ExpectedExit = 12
        ExpectedText = 'Invariant PinnedValidityCoversDeadline is violated'
    }
)

$failed = 0
foreach ($case in $cases) {
    $output = (& $shellPath -NoProfile -File $runner -Config $case.Config 2>&1 | Out-String)
    $actualExit = $LASTEXITCODE
    if ($actualExit -eq $case.ExpectedExit -and $output.Contains($case.ExpectedText)) {
        Write-Output "[通过] $($case.Name)：$($case.Config)"
    }
    else {
        $failed++
        Write-Output "[失败] $($case.Name)：exit=$actualExit，期望exit=$($case.ExpectedExit)"
        Write-Output $output
    }
}

if ($failed -gt 0) {
    throw "组合形式模型回归有 $failed 项不符合预期。"
}

Write-Output '组合形式模型回归全部符合预期：2个正向配置通过，4个负向缺陷均被指定不变量捕获。'
