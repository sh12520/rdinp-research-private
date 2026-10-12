param(
    [Parameter(Mandatory = $false)]
    [string]$JarPath = '',

    [Parameter(Mandatory = $false)]
    [int]$Workers = 1,

    [Parameter(Mandatory = $false)]
    [ValidateSet(
        'RDINP_DBC2PC.cfg',
        'RDINP_DBC2PC_abort.cfg',
        'RDINP_DBC2PC_one_down.cfg',
        'RDINP_DBC2PC_unsafe_carry_forward.cfg',
        'RDINP_DBC2PC_unsafe_commit_validity.cfg',
        'RDINP_DBC2PC_unsafe_local_abort.cfg',
        'RDINP_DBC2PC_unsafe_stale_accept.cfg',
        'RDINP_DBC2PC_no_quorum.cfg'
    )]
    [string]$Config = 'RDINP_DBC2PC.cfg'
)

$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($JarPath)) {
    $JarPath = Join-Path $PSScriptRoot '..\..\..\tools\tla\tla2tools-1.7.2.jar'
}
$resolvedJar = (Resolve-Path -LiteralPath $JarPath).Path
$resolvedModelDir = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$tempRoot = [System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
$metaDir = Join-Path $tempRoot ("rdinp-distributed-tlc-" + [Guid]::NewGuid().ToString('N'))
[void](New-Item -ItemType Directory -Path $metaDir)
$tlcExitCode = 1

Push-Location $resolvedModelDir
try {
    & java -XX:+UseParallelGC -jar $resolvedJar -workers $Workers -metadir $metaDir -config $Config RDINP_DBC2PC.tla
    $tlcExitCode = $LASTEXITCODE
}
finally {
    Pop-Location
    if (Test-Path -LiteralPath $metaDir) {
        $resolvedMetaDir = (Resolve-Path -LiteralPath $metaDir).Path
        $expectedPrefix = Join-Path $tempRoot 'rdinp-distributed-tlc-'
        if (-not $resolvedMetaDir.StartsWith($expectedPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "Refusing to clean unexpected TLC directory: $resolvedMetaDir"
        }
        Remove-Item -LiteralPath $resolvedMetaDir -Recurse -Force
    }
}

exit $tlcExitCode
