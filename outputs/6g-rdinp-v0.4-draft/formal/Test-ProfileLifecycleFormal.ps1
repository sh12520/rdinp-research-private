$ErrorActionPreference = 'Stop'
$runner = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'Run-ProfileLifecycleTLC.ps1')).Path
$shellPath = (Get-Process -Id $PID).Path

$cases = @(
    [pscustomobject]@{
        Name = '安全生命周期模型'
        Config = 'RDINP_ProfileLifecycle.cfg'
        ExpectedExit = 0
        ExpectedText = 'No error has been found'
    },
    [pscustomobject]@{
        Name = '错误重绑定在途 Profile'
        Config = 'RDINP_ProfileLifecycle_unsafe_repin.cfg'
        ExpectedExit = 12
        ExpectedText = 'Invariant PinnedProfileImmutable is violated'
    },
    [pscustomobject]@{
        Name = '撤销后错误准入'
        Config = 'RDINP_ProfileLifecycle_unsafe_admission.cfg'
        ExpectedExit = 12
        ExpectedText = 'Invariant NoAdmissionAfterRevocation is violated'
    },
    [pscustomobject]@{
        Name = '错误回滚已提交资源'
        Config = 'RDINP_ProfileLifecycle_unsafe_rollback.cfg'
        ExpectedExit = 12
        ExpectedText = 'Invariant CommitIsIrreversible is violated'
    },
    [pscustomobject]@{
        Name = '错误接受版本降级'
        Config = 'RDINP_ProfileLifecycle_unsafe_downgrade.cfg'
        ExpectedExit = 12
        ExpectedText = 'Invariant HeadVersionNeverRegresses is violated'
    }
)

$failed = 0
foreach ($case in $cases) {
    $output = (& $shellPath -NoProfile -File $runner -Config $case.Config 2>&1 | Out-String)
    $actualExit = $LASTEXITCODE
    $exitMatches = $actualExit -eq $case.ExpectedExit
    $textMatches = $output.Contains($case.ExpectedText)

    if ($exitMatches -and $textMatches) {
        Write-Output "[通过] $($case.Name)：$($case.Config)"
    }
    else {
        $failed++
        Write-Output "[失败] $($case.Name)：exit=$actualExit，期望 exit=$($case.ExpectedExit)"
        Write-Output $output
    }
}

if ($failed -gt 0) {
    throw "Profile 生命周期模型回归有 $failed 项不符合预期。"
}

Write-Output 'Profile 生命周期模型回归全部符合预期：1 个正向模型通过，4 个负向缺陷均被指定不变量捕获。'
