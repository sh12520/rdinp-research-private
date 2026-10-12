$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    pwsh -NoProfile -File .\probe_environment.ps1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Environment probe failed.' }

    $bashCandidates = @('C:\Program Files\Git\bin\bash.exe', 'C:\Program Files\Git\usr\bin\bash.exe')
    $bash = $bashCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $bash) { throw 'Git Bash is required for syntax-only shell validation.' }
    $executed = 0
    $passed = 0
    foreach ($script in Get-ChildItem -LiteralPath .\linux -Filter '*.sh' | Sort-Object Name) {
        $executed++
        & $bash -n $script.FullName
        if ($LASTEXITCODE -eq 0) { $passed++ } else { throw "Shell syntax failed: $($script.Name)" }
    }
    [ordered]@{
        validator = "$bash -n"
        executed = $executed
        passed = $passed
        failed = $executed - $passed
        scope = 'syntax-only; no Linux namespace, netem, netfilter or capture actions were executed'
    } | ConvertTo-Json | Set-Content -LiteralPath .\data\shell-syntax.json -Encoding utf8

    python .\validate_lab_package.py
    if ($LASTEXITCODE -ne 0) { throw 'Portable lab package validation failed.' }
    python .\analyze_environment_readiness.py
    if ($LASTEXITCODE -ne 0) { throw 'Environment readiness analysis failed.' }
    python -m unittest .\test_environment_readiness.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Environment readiness regression failed.' }
}
finally { Pop-Location }
$validation = Get-Content -Raw -LiteralPath .\data\package-validation.json | ConvertFrom-Json
Write-Output "Day57 static package passed; kernel baseline gate=$($validation.kernelEvidenceGate)."
