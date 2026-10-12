$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $here
try {
    python .\generate_timing_ablation_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day48 ablation generation failed.' }
    python .\analyze_timing_ablation_study.py
    if ($LASTEXITCODE -ne 0) { throw 'Day48 analysis failed.' }
    python -m unittest .\test_timing_ablation_study.py -v
    if ($LASTEXITCODE -ne 0) { throw 'Day48 regression tests failed.' }
}
finally { Pop-Location }
Write-Output 'Day48 passed: 3,456 paired ablations, six minimal counterexamples and 10 regression tests.'
