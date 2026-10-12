$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

$pythonFiles = @(
    (Join-Path $root 'linux/udp_absolute_client.py'),
    (Join-Path $root 'linux/udp_trial_server.py'),
    (Join-Path $root 'validate_matrix.py'),
    (Join-Path $root 'build_manifest.py'),
    (Join-Path $root 'verify_manifest.py'),
    (Join-Path $root 'test_package.py')
)
foreach ($file in $pythonFiles) {
    python -m py_compile $file
    if ($LASTEXITCODE -ne 0) { throw "Python compile failed: $file" }
}

$gitBashCandidates = @(
    'C:\Program Files\Git\bin\bash.exe',
    'C:\Program Files\Git\usr\bin\bash.exe',
    'C:\Program Files (x86)\Git\bin\bash.exe'
)
$bash = $gitBashCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $bash) { throw 'Git Bash is required for local shell syntax checks; WSL is not required' }
Get-ChildItem (Join-Path $root 'linux') -Filter '*.sh' | Sort-Object Name | ForEach-Object {
    $unixPath = $_.FullName -replace '\\', '/'
    & $bash -n $unixPath
    if ($LASTEXITCODE -ne 0) { throw "bash -n failed: $($_.FullName)" }
}

python (Join-Path $root 'test_package.py')
if ($LASTEXITCODE -ne 0) { throw 'Day58 v3 protocol regression tests failed' }

python (Join-Path $root 'build_manifest.py')
if ($LASTEXITCODE -ne 0) { throw 'Day58 manifest generation failed' }

Write-Host 'DAY58 V3 PROTOCOL PACKAGE CHECK: PASS'
