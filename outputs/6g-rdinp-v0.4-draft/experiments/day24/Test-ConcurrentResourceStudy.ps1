$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
python -m unittest discover -s $here -p 'test_*.py' -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python (Join-Path $here 'run_concurrent_resource_study.py')
exit $LASTEXITCODE
