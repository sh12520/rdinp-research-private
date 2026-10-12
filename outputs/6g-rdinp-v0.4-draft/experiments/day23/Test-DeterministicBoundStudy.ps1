$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
python -m unittest discover -s $here -p 'test_*.py' -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python (Join-Path $here 'run_deterministic_bound_study.py')
exit $LASTEXITCODE
