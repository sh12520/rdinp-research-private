param(
    [Parameter(Mandatory = $false)]
    [string]$JarPath = "$PSScriptRoot\..\..\..\tools\tla\tla2tools-1.7.2.jar",

    [Parameter(Mandatory = $false)]
    [int]$Workers = 1,

    [Parameter(Mandatory = $false)]
    [ValidateSet(
        'RDINP_TimedProfile.cfg',
        'RDINP_TimedProfile_asymmetric.cfg',
        'RDINP_TimedProfile_unsafe_repin.cfg',
        'RDINP_TimedProfile_unsafe_cancel_commit.cfg',
        'RDINP_TimedProfile_unsafe_rollback.cfg',
        'RDINP_TimedProfile_unsafe_short_validity.cfg'
    )]
    [string]$Config = 'RDINP_TimedProfile.cfg'
)

$ErrorActionPreference = 'Stop'
$resolvedJar = (Resolve-Path -LiteralPath $JarPath).Path
$resolvedModelDir = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$tempRoot = [System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
$metaDir = Join-Path $tempRoot ("rdinp-combined-tlc-" + [Guid]::NewGuid().ToString('N'))
[void](New-Item -ItemType Directory -Path $metaDir)
$tlcExitCode = 1

Push-Location $resolvedModelDir
try {
    & java -XX:+UseParallelGC -jar $resolvedJar -workers $Workers -metadir $metaDir -config $Config RDINP_TimedProfile.tla
    $tlcExitCode = $LASTEXITCODE
}
finally {
    Pop-Location
    if (Test-Path -LiteralPath $metaDir) {
        $resolvedMetaDir = (Resolve-Path -LiteralPath $metaDir).Path
        $expectedPrefix = Join-Path $tempRoot 'rdinp-combined-tlc-'
        if (-not $resolvedMetaDir.StartsWith($expectedPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "拒绝清理非预期 TLC 临时目录：$resolvedMetaDir"
        }
        Remove-Item -LiteralPath $resolvedMetaDir -Recurse -Force
    }
}

exit $tlcExitCode
