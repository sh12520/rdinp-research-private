$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Get-ChildItem $root -Filter '*.py' | ForEach-Object {
    python -m py_compile $_.FullName
    if ($LASTEXITCODE -ne 0) { throw "Python compile failed: $($_.FullName)" }
}
Get-ChildItem (Join-Path $root 'linux') -Filter '*.py' | ForEach-Object {
    python -m py_compile $_.FullName
    if ($LASTEXITCODE -ne 0) { throw "Python compile failed: $($_.FullName)" }
}

$candidates = @(
    'C:\Program Files\Git\bin\bash.exe',
    'C:\Program Files\Git\usr\bin\bash.exe'
)
$bash = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $bash) { throw 'Git Bash not found; WSL is not required' }
Get-ChildItem (Join-Path $root 'linux') -Filter '*.sh' | Sort-Object Name | ForEach-Object {
    $path = $_.FullName -replace '\\', '/'
    & $bash -n $path
    if ($LASTEXITCODE -ne 0) { throw "bash -n failed: $($_.FullName)" }
}

python (Join-Path $root 'test_package.py')
if ($LASTEXITCODE -ne 0) { throw 'Regression tests failed' }
python (Join-Path $root 'build_manifest.py')
if ($LASTEXITCODE -ne 0) { throw 'Manifest generation failed' }
python (Join-Path $root 'verify_manifest.py') $root
if ($LASTEXITCODE -ne 0) { throw 'Manifest verification failed' }
Write-Host 'V3 CALIBRATION PACKAGE CHECK: PASS'
