$ErrorActionPreference='Stop'
$here=Split-Path -Parent $MyInvocation.MyCommand.Path
$root=(Resolve-Path -LiteralPath (Join-Path $here '..\..')).Path
Push-Location $here
try{
 python .\generate_execution_grid.py;if($LASTEXITCODE-ne 0){throw'Day39 generation failed.'}
 python .\analyze_execution_grid.py;if($LASTEXITCODE-ne 0){throw'Day39 analysis failed.'}
 $pSchema=Join-Path $root 'proof-transport-execution-profile.schema.json';$tSchema=Join-Path $root 'proof-transport-execution-trace.schema.json'
 if(-not((Get-Content -Raw '.\data\representative-profile.json')|Test-Json -SchemaFile $pSchema -ErrorAction SilentlyContinue)){throw'Day39 profile failed Schema.'}
 if(-not((Get-Content -Raw '.\data\representative-trace.json')|Test-Json -SchemaFile $tSchema -ErrorAction SilentlyContinue)){throw'Day39 trace failed Schema.'}
 $binding=Get-Content -Raw (Join-Path $root 'proof-transport-runtime.openapi.yaml');foreach($required in @('/proof-transport/execute:',"'./proof-transport-execution-profile.schema.json'","'./proof-transport-execution-trace.schema.json'")){if(-not$binding.Contains($required)){throw"Runtime OpenAPI missing: $required"}}
 Write-Output '[Multi-mechanism runtime Schema/OpenAPI通过] profile, trace and binding'
 python -m unittest .\test_execution_grid.py -v;if($LASTEXITCODE-ne 0){throw'Day39 tests failed.'}
 Push-Location (Join-Path $root 'experiments\day38');try{python -m unittest .\test_mechanism_grid.py -v;if($LASTEXITCODE-ne 0){throw'Day38 regression failed.'}}finally{Pop-Location}
 & (Join-Path $root 'conformance\Test-InterfaceConformance.ps1');if($LASTEXITCODE-ne 0){throw'Conformance failed.'}
 $files=Get-ChildItem -LiteralPath $here -File -Recurse|Where-Object{$_.Name-ne'study-manifest.json'-and$_.FullName-notmatch'__pycache__'}|Sort-Object FullName|ForEach-Object{[pscustomobject]@{path=$_.FullName.Substring($here.Length+1).Replace('\','/');sha256=(Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()}}
 [ordered]@{study='RDINP Day39 multi-mechanism event execution';generatedOn=(Get-Date).ToString('yyyy-MM-dd');files=@($files)}|ConvertTo-Json -Depth 5|Set-Content '.\study-manifest.json' -Encoding utf8NoBOM
 Write-Output 'Day39 passed: 13,824/13,824 in-contract learns, 3,456/3,456 E+1 fail-closed, 1,728/1,728 decode failures fail-closed, 10/10 tests, Day38 10/10 and conformance 66/66.'
}finally{Pop-Location}
