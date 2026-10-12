$ErrorActionPreference = 'Stop'
$runner = (Resolve-Path (Join-Path $PSScriptRoot '运行TimedTLC.ps1')).Path
$shellPath = (Get-Process -Id $PID).Path

$cases = @(
    [pscustomobject]@{
        Name = '对称有界时延'
        Config = 'RDINP_timed.cfg'
        ExpectedExit = 0
        ExpectedText = 'No error has been found'
    },
    [pscustomobject]@{
        Name = '上下行不对称'
        Config = 'RDINP_timed_asymmetric.cfg'
        ExpectedExit = 0
        ExpectedText = 'No error has been found'
    },
    [pscustomobject]@{
        Name = '短租约且绕过提交守卫'
        Config = 'RDINP_timed_short_lease.cfg'
        ExpectedExit = 12
        ExpectedText = 'Invariant NoAbortAfterPersistedCommit is violated'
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
    throw "Timed 模型回归有 $failed 项不符合预期。"
}

Write-Output 'Timed 模型回归全部符合预期：2 个正向通过，1 个负向对照被捕获。'
